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


@pytest.fixture
def connection(event_service, monkeypatch) -> FakeConnection:
    """The thread's connection to RabbitMQ replaced by a fake without a network."""
    fake = FakeConnection()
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
def published(monkeypatch) -> List[Tuple[str, str, str]]:
    """The messages the thread publishes on connections of their own: (exchange, routing key, body)."""
    messages = []
    monkeypatch.setattr(main, "publish", lambda exchange, routing_key, body: messages.append((exchange, routing_key, body)))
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


class CrashEvents:
    """The crash events that the thread sends to the clients, each with the state of the thread when it was sent"""

    def __init__(self, thread: MainThread):
        self.events = []
        thread.sub = self
        self._thread = thread

    def send(self, message_type: str, message_subtype: str, **parameters):
        if message_type == "crash":
            self.events.append((message_type, message_subtype, self._thread.get_state(), parameters))


class TestExperimentEnd:
    def test_normal_end_publishes_the_termination_event_once_and_leaves_the_thread_idle(
            self, get_experiment, connection, components, published):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        connection.deliver_stop()

        thread.run()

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

    @pytest.mark.parametrize("make_crash, error", CRASHES.values(), ids=CRASHES.keys())
    def test_crash_publishes_the_termination_event_once_and_leaves_the_thread_idle(
            self, get_experiment, make_crash, error, connection, components, published, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        make_crash(connection, components, monkeypatch)

        with pytest.raises(error):
            thread.run()

        assert published == one_termination_event(thread)
        assert thread.get_state() == MainThread.State.IDLE
        connection.connection.close.assert_called_once()

    @pytest.mark.parametrize("make_crash, error", CRASHES.values(), ids=CRASHES.keys())
    def test_crash_sends_one_crash_event_with_its_reason_once_the_thread_is_idle(
            self, get_experiment, make_crash, error, connection, components, published, monkeypatch):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        crashes = CrashEvents(thread)
        make_crash(connection, components, monkeypatch)

        with pytest.raises(error) as raised:
            thread.run()

        assert len(crashes.events) == 1
        message_type, message_subtype, state, parameters = crashes.events[0]
        assert (message_type, message_subtype, state) == ("crash", "experiment", MainThread.State.IDLE)
        assert parameters == {"experiment_id": thread.experiment.unique_id, "reason": f"{error.__name__}: {raised.value}"}

    def test_crash_before_the_experiment_exists_sends_a_crash_event_without_an_experiment(self, get_experiment, published):
        description = get_experiment(0)[0]
        del description["Context"]
        thread = MainThread(experiment_setup=description)
        crashes = CrashEvents(thread)

        with pytest.raises(KeyError):
            thread.run()

        assert [(message_type, message_subtype, parameters["experiment_id"]) for message_type, message_subtype, _, parameters
                in crashes.events] == [("crash", "experiment", None)]

    def test_failing_send_of_the_crash_event_is_logged_and_the_crash_stays_the_exception_of_the_run(
            self, get_experiment, connection, components, published, caplog):
        send_error = ConnectionError("broker is down")

        class FailingApi:
            def send(self, message_type, message_subtype, **parameters):
                if message_type == "crash":
                    raise send_error

        components["ConfigurationSelection"].side_effect = crash
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        thread.sub = FailingApi()

        with caplog.at_level(logging.ERROR), pytest.raises(Crash):
            thread.run()

        assert is_logged_with_traceback(caplog, send_error)
        assert published == one_termination_event(thread)
        assert thread.get_state() == MainThread.State.IDLE
        connection.connection.close.assert_called_once()

    def test_normal_end_sends_no_crash_event(self, get_experiment, connection, components, published):
        thread = MainThread(experiment_setup=get_experiment(0)[0])
        crashes = CrashEvents(thread)
        connection.deliver_stop()

        thread.run()

        assert crashes.events == []

    def test_crash_while_the_connection_is_opened_publishes_the_termination_event_and_closes_nothing(
            self, get_experiment, event_service, components, published, monkeypatch):
        def refuse(*args, **kwargs):
            raise ConnectionError("broker is down")

        monkeypatch.setattr(main.pika, "BlockingConnection", refuse)
        thread = MainThread(experiment_setup=get_experiment(0)[0])

        with pytest.raises(ConnectionError):
            thread.run()

        assert published == one_termination_event(thread)
        assert thread.get_state() == MainThread.State.IDLE

    def test_crash_before_the_experiment_exists_publishes_nothing_and_leaves_the_thread_idle(self, get_experiment, published):
        description = get_experiment(0)[0]
        del description["Context"]
        thread = MainThread(experiment_setup=description)

        with pytest.raises(KeyError):
            thread.run()

        assert published == []
        assert thread.get_state() == MainThread.State.IDLE

    def test_failing_publish_of_the_termination_event_is_logged_and_the_crash_stays_the_exception_of_the_run(
            self, get_experiment, connection, components, monkeypatch, caplog):
        publish_error = ConnectionError("broker is down")

        def failing_publish(exchange, routing_key, body):
            raise publish_error

        monkeypatch.setattr(main, "publish", failing_publish)
        components["ConfigurationSelection"].side_effect = crash
        thread = MainThread(experiment_setup=get_experiment(0)[0])

        with caplog.at_level(logging.ERROR), pytest.raises(Crash):
            thread.run()

        assert is_logged_with_traceback(caplog, publish_error)
        assert thread.get_state() == MainThread.State.IDLE
        connection.connection.close.assert_called_once()

    def test_failing_close_of_the_connection_is_logged_and_the_crash_stays_the_exception_of_the_run(
            self, get_experiment, connection, components, published, caplog):
        close_error = ConnectionError("socket is gone")
        connection.connection.close.side_effect = close_error
        components["ConfigurationSelection"].side_effect = crash
        thread = MainThread(experiment_setup=get_experiment(0)[0])

        with caplog.at_level(logging.ERROR), pytest.raises(Crash):
            thread.run()

        assert is_logged_with_traceback(caplog, close_error)
        assert published == one_termination_event(thread)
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

        assert set(thread.exchanges) <= declared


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
