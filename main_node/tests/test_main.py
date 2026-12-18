import json
import logging
from pathlib import Path
from typing import Callable, Dict, List, Tuple
from unittest.mock import MagicMock

import pytest

import main
from main import MainThread

TERMINATION_EXCHANGE = "experiment_termination_exchange"
BROKER_DEFINITIONS = Path(__file__).resolve().parents[2] / "event_service/bin/definitions.json"


class Crash(Exception):
    """The failure a test makes a component of the experiment raise."""


class FakeConnection:
    """
    The thread's connection to RabbitMQ and the messages its running loop delivers.
    Each call of the loop's `process_data_events` performs the next delivery of `deliveries`.
    """

    def __init__(self):
        self.connection = MagicMock()
        self.channel = self.connection.channel.return_value
        self.channel.connection.process_data_events.side_effect = self._deliver
        self.channel.basic_consume.side_effect = self._consume
        self.deliveries: List[Callable[[], None]] = []
        self.consumers: Dict[str, Callable] = {}

    def _consume(self, queue, on_message_callback, **kwargs):
        self.consumers[queue] = on_message_callback

    def _deliver(self, **kwargs):
        assert self.deliveries, "the experiment's loop is still running with nothing left to deliver"
        self.deliveries.pop(0)()

    def consumer(self, queue_prefix: str) -> Callable:
        """The callback that consumes the queue of the experiment that starts with the prefix."""
        callbacks = [callback for queue, callback in self.consumers.items() if queue.startswith(queue_prefix)]
        assert len(callbacks) == 1
        return callbacks[0]

    def deliver_stop(self):
        self.deliveries.append(lambda: self.consumer("stop_experiment_exchange")(None, None, None, b"stopped"))

    def deliver_crash(self, body: bytes):
        self.deliveries.append(lambda: self.consumer("experiment_crash_exchange")(None, None, None, body))

    def deliver_result(self, body: bytes):
        self.deliveries.append(lambda: self.consumer("configurations_results_exchange")(None, None, None, body))


@pytest.fixture
def event_service(monkeypatch):
    """The address of the event service, which the thread reads from the environment."""
    monkeypatch.setenv("BRISE_EVENT_SERVICE_HOST", "unused")
    monkeypatch.setenv("BRISE_EVENT_SERVICE_AMQP_PORT", "0")


TERMINATION_EVENT = "termination event"
DELETE_QUEUES = "delete queues"
CLOSE_CONNECTION = "close connection"
CRASH_EVENT = "crash event"
# the steps of the end of a crashed experiment; the end of a stopped one has no crash event
STEPS_OF_THE_END = [TERMINATION_EVENT, DELETE_QUEUES, CLOSE_CONNECTION, CRASH_EVENT]


@pytest.fixture
def steps() -> List[str]:
    """What the thread does to end the experiment, in the order it is done: the `STEPS_OF_THE_END` it tried. A crash event is
    recorded when the thread's `sub` is a `CrashEvents` or a `FailingCrashEvents`."""
    return []


@pytest.fixture
def deleted(steps, monkeypatch) -> List[List[str]]:
    """The queues the thread deletes on a connection of its own, one list per call of the deletion; nothing is deleted."""
    calls = []

    def record(queues):
        steps.append(DELETE_QUEUES)
        calls.append(list(queues))

    monkeypatch.setattr(main, "delete_queues", record)
    return calls


@pytest.fixture
def connection(event_service, steps, deleted, monkeypatch) -> FakeConnection:
    """The thread's connection to RabbitMQ replaced by a fake without a network."""
    fake = FakeConnection()
    fake.connection.close.side_effect = lambda: steps.append(CLOSE_CONNECTION)
    monkeypatch.setattr(main.pika, "BlockingConnection", lambda *args, **kwargs: fake.connection)
    return fake


@pytest.fixture
def components(monkeypatch) -> Dict[str, MagicMock]:
    """The components the thread builds, replaced by stubs."""
    stubs = {}
    for name in ["ReconfigurationModule", "StopConditionSelector", "WSClient", "RepeaterOrchestration",
                 "ConfigurationSelection", "ReconfigurationBehaviourMock"]:
        stubs[name] = MagicMock(name=name)
        monkeypatch.setattr(main, name, stubs[name])
    return stubs


@pytest.fixture
def published(steps, monkeypatch) -> List[Tuple[str, str, str]]:
    """The messages the thread publishes on connections of their own: (exchange, routing key, body)."""
    messages = []

    def record(exchange, routing_key, body):
        messages.append((exchange, routing_key, body))
        if exchange == TERMINATION_EXCHANGE:
            steps.append(TERMINATION_EVENT)

    monkeypatch.setattr(main, "publish", record)
    return messages


def one_termination_event(thread: MainThread) -> List[Tuple[str, str, str]]:
    return [(TERMINATION_EXCHANGE, thread.experiment.unique_id, "")]


def crash(*args, **kwargs):
    raise Crash()


def is_logged_with_traceback(caplog, error: Exception) -> bool:
    return any(record.exc_info and record.exc_info[1] is error for record in caplog.records)


def crash_while_building(connection, components, monkeypatch):
    components["ConfigurationSelection"].side_effect = crash


def crash_on_a_result_that_is_not_json(connection, components, monkeypatch):
    connection.deliver_result(b"not json")


def crash_in_the_final_report(connection, components, monkeypatch):
    monkeypatch.setattr(main.Experiment, "get_final_report_and_result", crash)
    connection.deliver_stop()


def crash_reported_by_a_component(connection, components, monkeypatch):
    connection.deliver_crash(b"repeater: ValueError: no tasks")


# where a crash happens, as (what makes it happen, the exception that ends the run)
CRASHES = {
    "building the components": (crash_while_building, Crash),
    "a result that is not JSON": (crash_on_a_result_that_is_not_json, json.JSONDecodeError),
    "the final report": (crash_in_the_final_report, Crash),
    "a component": (crash_reported_by_a_component, main.ComponentCrash),
}


def end_by_a_stop(connection, components, monkeypatch):
    connection.deliver_stop()


# how the run ends, as (what makes it end, the exception that ends the run, None for a run that returns)
ENDS = {"a stop": (end_by_a_stop, None), **CRASHES}


def run_to_its_end(thread: MainThread, error):
    if error is None:
        thread.run()
    else:
        with pytest.raises(error):
            thread.run()


class CrashEvents:
    """The crash events that the thread sends to the clients, each with the state of the thread when it was sent"""

    def __init__(self, thread: MainThread, steps: List[str]):
        self.events = []
        thread.sub = self
        self._thread = thread
        self._steps = steps

    def send(self, message_type: str, message_subtype: str, **parameters):
        if message_type == "crash":
            self._steps.append(CRASH_EVENT)
            self.events.append((message_type, message_subtype, self._thread.get_state(), parameters))


class FailingCrashEvents:
    """The clients' API of a thread that cannot send a crash event"""

    def __init__(self, thread: MainThread, steps: List[str], error: Exception):
        thread.sub = self
        self._steps = steps
        self._error = error

    def send(self, message_type: str, message_subtype: str, **parameters):
        if message_type == "crash":
            self._steps.append(CRASH_EVENT)
            raise self._error


def declared_queues(connection: FakeConnection) -> List[str]:
    """The queues the thread declared on its connection."""
    return [call.kwargs["queue"] for call in connection.channel.queue_declare.call_args_list]


class TestExperimentEnd:
    @pytest.mark.parametrize("make_end, error", ENDS.values(), ids=ENDS.keys())
    def test_end_publishes_the_termination_event_once_and_leaves_the_thread_idle(
            self, get_experiment, make_end, error, connection, components, published, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        make_end(connection, components, monkeypatch)

        run_to_its_end(thread, error)

        assert connection.deliveries == []
        assert published == one_termination_event(thread)
        assert thread.get_state() == MainThread.State.IDLE
        connection.connection.close.assert_called_once()

    def test_final_report_is_made_before_the_termination_event_is_published(
            self, get_experiment, connection, components, published, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        observed = []

        def report(experiment, **kwargs):
            observed.append((thread.get_state(), list(published)))

        monkeypatch.setattr(main.Experiment, "get_final_report_and_result", report)
        connection.deliver_stop()

        thread.run()

        assert connection.deliveries == []
        assert observed == [(MainThread.State.SHUTTING_DOWN, [])]
        assert published == one_termination_event(thread)

    @pytest.mark.parametrize("make_end, error", ENDS.values(), ids=ENDS.keys())
    def test_end_deletes_the_declared_queues_and_tries_its_steps_in_order(
            self, get_experiment, make_end, error, connection, deleted, components, published, steps, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        CrashEvents(thread, steps)
        make_end(connection, components, monkeypatch)

        run_to_its_end(thread, error)

        declared = declared_queues(connection)
        assert declared
        assert len(deleted) == 1 and sorted(deleted[0]) == sorted(declared)
        assert steps == (STEPS_OF_THE_END if error else STEPS_OF_THE_END[:-1])

    @pytest.mark.parametrize("make_crash, error", CRASHES.values(), ids=CRASHES.keys())
    def test_crash_sends_one_crash_event_with_its_reason_once_the_thread_is_idle(
            self, get_experiment, make_crash, error, connection, components, published, steps, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        crashes = CrashEvents(thread, steps)
        make_crash(connection, components, monkeypatch)

        with pytest.raises(error) as raised:
            thread.run()

        assert len(crashes.events) == 1
        message_type, message_subtype, state, parameters = crashes.events[0]
        assert (message_type, message_subtype, state) == ("crash", "experiment", MainThread.State.IDLE)
        assert parameters == {"experiment_id": thread.experiment.unique_id, "reason": f"{error.__name__}: {raised.value}"}

    def test_crash_before_the_experiment_exists_sends_a_crash_event_without_an_experiment(self, get_experiment, published, steps):
        description = get_experiment(0)[0]
        del description["Context"]
        thread = MainThread(experiment_setup=description)
        crashes = CrashEvents(thread, steps)

        with pytest.raises(KeyError):
            thread.run()

        assert [(message_type, message_subtype, parameters["experiment_id"]) for message_type, message_subtype, _, parameters
                in crashes.events] == [("crash", "experiment", None)]

    def test_normal_end_sends_no_crash_event(self, get_experiment, connection, components, published, steps):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        crashes = CrashEvents(thread, steps)
        connection.deliver_stop()

        thread.run()

        assert crashes.events == []

    def test_crash_while_the_connection_is_opened_publishes_the_termination_event_deletes_the_queues_and_closes_nothing(
            self, get_experiment, event_service, components, published, deleted, steps, monkeypatch):
        def refuse(*args, **kwargs):
            raise ConnectionError("broker is down")

        monkeypatch.setattr(main.pika, "BlockingConnection", refuse)
        thread = MainThread(experiment_setup=get_experiment(0)[0])

        with pytest.raises(ConnectionError):
            thread.run()

        assert published == one_termination_event(thread)
        # on a connection of its own: the experiment's one never opened
        assert [sorted(queues) for queues in deleted] == [sorted(exchange + thread.experiment.unique_id for exchange in MainThread.EXPERIMENT_EXCHANGES)]
        assert steps == [TERMINATION_EVENT, DELETE_QUEUES]
        assert thread.get_state() == MainThread.State.IDLE

    def test_crash_before_the_experiment_exists_publishes_nothing_deletes_nothing_and_leaves_the_thread_idle(
            self, get_experiment, published, deleted):
        description = get_experiment(0)[0]
        del description["Context"]
        thread = MainThread(experiment_setup=description)

        with pytest.raises(KeyError):
            thread.run()

        assert published == []
        assert deleted == []
        assert thread.get_state() == MainThread.State.IDLE

    @pytest.mark.parametrize("failing_step", STEPS_OF_THE_END)
    def test_failing_step_of_the_end_is_logged_and_the_crash_stays_the_exception_of_the_run(
            self, get_experiment, failing_step, connection, components, published, deleted, steps, monkeypatch, caplog):
        step_error = ConnectionError(f"the {failing_step} failed")
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        CrashEvents(thread, steps)

        def fail(*args, **kwargs):
            steps.append(failing_step)
            raise step_error

        if failing_step == TERMINATION_EVENT:
            monkeypatch.setattr(main, "publish", fail)
        elif failing_step == DELETE_QUEUES:
            monkeypatch.setattr(main, "delete_queues", fail)
        elif failing_step == CRASH_EVENT:
            FailingCrashEvents(thread, steps, step_error)
        else:
            connection.connection.close.side_effect = fail
        components["ConfigurationSelection"].side_effect = crash

        with caplog.at_level(logging.ERROR), pytest.raises(Crash):
            thread.run()

        assert is_logged_with_traceback(caplog, step_error)
        assert steps == STEPS_OF_THE_END
        assert thread.get_state() == MainThread.State.IDLE

    def test_crash_reported_by_a_component_ends_the_experiment_without_a_final_report(
            self, get_experiment, connection, components, published, monkeypatch):
        reports = []
        monkeypatch.setattr(main.Experiment, "get_final_report_and_result", lambda experiment, **kwargs: reports.append(experiment))
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        connection.deliver_crash(b"repeater: ValueError: no tasks")

        with pytest.raises(main.ComponentCrash, match="repeater: ValueError: no tasks"):
            thread.run()

        assert connection.deliveries == []
        assert reports == []
        assert published == one_termination_event(thread)
        assert thread.get_state() == MainThread.State.IDLE
        connection.connection.close.assert_called_once()

    def test_every_exchange_of_the_experiment_is_declared_by_the_broker(self, get_experiment, connection, components, published):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        connection.deliver_stop()
        thread.run()

        with open(BROKER_DEFINITIONS) as file:
            declared = {exchange["name"] for exchange in json.load(file)["exchanges"]}

        assert set(MainThread.EXPERIMENT_EXCHANGES) <= declared


STOP_EXCHANGE = "stop_experiment_exchange"
STOP_REASON = "asked by a client"


def request_stop_while_running(thread: MainThread, connection: FakeConnection, monkeypatch):
    connection.deliveries.append(lambda: thread.request_stop(STOP_REASON))


def request_stop_while_built(thread: MainThread, connection: FakeConnection, monkeypatch):
    def open_connection(*args, **kwargs):
        thread.request_stop(STOP_REASON)
        return connection.connection

    monkeypatch.setattr(main.pika, "BlockingConnection", open_connection)


class TestStopRequest:
    @pytest.mark.parametrize("request_stop", [request_stop_while_running, request_stop_while_built],
                             ids=["while the experiment runs", "while the experiment is built"])
    def test_stop_is_published_once_to_the_experiment_when_it_can_receive_it(
            self, request_stop, get_experiment, connection, components, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        stops = []  # (message, whether the experiment's stop queue was consumed when it was published)
        monkeypatch.setattr(main, "publish", lambda exchange, routing_key, body: exchange == STOP_EXCHANGE and stops.append(
            ((exchange, routing_key, body), any(queue.startswith(STOP_EXCHANGE) for queue in connection.consumers))))
        request_stop(thread, connection, monkeypatch)
        connection.deliver_stop()

        thread.run()

        assert stops == [((STOP_EXCHANGE, thread.experiment.unique_id, STOP_REASON), True)]

    def test_stop_requested_before_the_experiment_exists_publishes_nothing(self, get_experiment, published, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])

        def crash_building_the_search_space(*args, **kwargs):
            thread.request_stop(STOP_REASON)
            raise Crash()

        monkeypatch.setattr(main, "SearchSpace", crash_building_the_search_space)

        with pytest.raises(Crash):
            thread.run()

        assert published == []

    def test_experiment_does_not_consume_the_shared_stop_queue(self, get_experiment, connection, components, published):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        connection.deliver_stop()

        thread.run()

        assert "stop_experiment_queue" not in connection.consumers
