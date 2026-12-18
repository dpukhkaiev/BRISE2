import importlib.util
import inspect
import json
import logging
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, create_autospec

import pika
import pytest
from pika.adapters.blocking_connection import BlockingChannel

os.environ["TEST_MODE"] = 'UNIT_TEST'

from main import MainThread
from tools.front_API import API

API_SUPREME = Path(__file__).resolve().parents[1] / "api-supreme.py"
PLOT_METHODS = {
    "hyperparameter_importances": "calculate_importances",
    "pareto_front": "calculate_pareto",
    "contour": "calculate_contour",
}
# plot request bodies a client could send by mistake, as bytes as pika delivers them
MALFORMED_PLOT_BODIES = {
    "invalid JSON": b"not json",
    "not UTF-8": b"\xff",
    "not an object": b"[]",
    "no plot": json.dumps({"payload": {"parameters": ["p"]}}).encode(),
    "plot that is not a name": json.dumps({"plot": [], "payload": {"parameters": ["p"]}}).encode(),
}
# the connection is replaced, so the threads never use the address they are given
UNUSED_HOST = "unused"
UNUSED_PORT = 0
PLOT_QUEUE = "main_plot_queue"
# the delivery of every request, which its acknowledgement must name
DELIVERY_TAG = 7
# where a request wants its reply, and the id that ties the reply to the request
REPLY_QUEUE = "reply-queue"
CORRELATION_ID = "correlation-1"
OTHER_QUEUES = ["main_start_queue", "main_status_queue", "main_stop_queue", "main_download_dump_queue"]


class MainThreadStub:
    """MainThread that runs no experiment: it holds the setup it is given as its `experiment`, a state, and the stops it is asked for."""
    State = MainThread.State

    def __init__(self, experiment_setup=None):
        self.experiment = experiment_setup
        self.state = self.State.IDLE
        self.stops = []

    def start(self):
        pass

    def get_state(self):
        return self.state

    def request_stop(self, reason):
        self.stops.append(reason)


def named_arguments(method_name, args, kwargs):
    """The arguments of a call of a BlockingChannel method by name, whether passed by position or by keyword."""
    signature = inspect.signature(getattr(BlockingChannel, method_name))
    bound = signature.bind(None, *args, **kwargs)
    bound.apply_defaults()
    return bound.arguments


def arguments_of_call(method_name, call):
    """The arguments of a recorded call of a BlockingChannel method by name, passed by position or by keyword."""
    return named_arguments(method_name, call.args, call.kwargs)


def refuse_unencodable_publish(*args, **kwargs):
    """What pika does with a publish whose routing key is not a string (a request without `reply_to`): it raises."""
    publish = named_arguments("basic_publish", args, kwargs)
    pika.spec.Basic.Publish(exchange=publish["exchange"], routing_key=publish["routing_key"]).encode()


def new_channel():
    channel = create_autospec(BlockingChannel, instance=True)
    channel._consumer_infos = {}  # a consume loop over no consumers ends at once
    channel.basic_publish.side_effect = refuse_unencodable_publish
    return channel


@pytest.fixture
def connections(monkeypatch):
    """Every connection opened while a test runs, each with a channel of its own, without RabbitMQ."""
    opened = []

    def open_connection(*args, **kwargs):
        connection = MagicMock()
        connection.channel.return_value = new_channel()
        opened.append(connection)
        return connection

    monkeypatch.setattr(pika, "BlockingConnection", open_connection)
    return opened


@pytest.fixture
def api_supreme(connections, monkeypatch):
    """api-supreme.py (its name has a hyphen) loaded with MainThread replaced."""
    API._instance = None
    spec = importlib.util.spec_from_file_location("api_supreme", API_SUPREME)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    module.MainThread = MainThreadStub
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    yield module
    API._instance = None


@pytest.fixture
def plot_service(api_supreme):
    """The PlotService of the module, which answers each plot with a result that names the method that computed it."""
    service = create_autospec(api_supreme.PlotService, instance=True)
    for method_name in PLOT_METHODS.values():
        getattr(service, method_name).return_value = {"computed by": method_name}
    api_supreme.PlotService = lambda: service
    return service


@pytest.fixture
def consumer(api_supreme, plot_service):
    return api_supreme.ConsumerThread(UNUSED_HOST, UNUSED_PORT)


@pytest.fixture
def plot_consumer(api_supreme, plot_service, consumer):
    return api_supreme.PlotConsumerThread(UNUSED_HOST, UNUSED_PORT, consumer)


def raw_request(body, headers=None, reply_to=REPLY_QUEUE):
    """The (channel, method, properties, body) of a callback for a request whose body is the given bytes."""
    properties = SimpleNamespace(reply_to=reply_to, correlation_id=CORRELATION_ID, headers=headers)
    return new_channel(), SimpleNamespace(delivery_tag=DELIVERY_TAG), properties, body


def request(body, headers=None, reply_to=REPLY_QUEUE):
    """The (channel, method, properties, body) of a callback for a request of the given body, sent as JSON."""
    return raw_request(json.dumps(body).encode(), headers, reply_to)


def plot_request(plot, payload=None, reply_to=REPLY_QUEUE):
    return request({"plot": plot, "payload": payload or {"parameters": ["p"]}}, reply_to=reply_to)


def assert_acknowledged(channel):
    """The request's delivery acknowledged, once."""
    assert len(channel.basic_ack.call_args_list) == 1
    assert arguments_of_call("basic_ack", channel.basic_ack.call_args)["delivery_tag"] == DELIVERY_TAG


def assert_replied(channel, expected_body):
    """One reply on the request's reply queue with its correlation id, then its acknowledgement."""
    assert len(channel.basic_publish.call_args_list) == 1
    reply = arguments_of_call("basic_publish", channel.basic_publish.call_args)
    assert reply["routing_key"] == REPLY_QUEUE
    assert reply["properties"].correlation_id == CORRELATION_ID
    assert json.loads(reply["body"]) == expected_body
    assert_acknowledged(channel)


def consumed_queues(channel):
    """{queue: callback} of the consumers a channel was given."""
    consumed = {}
    for call in channel.basic_consume.call_args_list:
        consume = arguments_of_call("basic_consume", call)
        consumed[consume["queue"]] = consume["on_message_callback"]
    return consumed


class TestPlotRequestsFollowTheCurrentExperiment:
    def test_plot_request_after_start_is_answered_for_the_new_experiment(self, consumer, plot_consumer, plot_service):
        consumer.MAIN_THREAD.experiment = "experiment A"
        new_description = {"Context": {"name": "experiment B"}}
        channel, method, properties, body = request({"Method": "GET", "Description": new_description},
                                                    headers={"body_type": "json"})
        consumer.main_start(channel, method, properties, body)

        plot_channel, plot_method, plot_properties, plot_body = plot_request("contour", {"parameters": ["p"]})
        plot_consumer.plot_callback(plot_channel, plot_method, plot_properties, plot_body)

        plot_service.calculate_contour.assert_called_once_with({"parameters": ["p"]}, new_description)


class TestPlotRequestReplies:
    @pytest.mark.parametrize("plot", PLOT_METHODS)
    def test_plot_request_is_answered_with_the_result_of_its_plot_computation(self, plot_consumer, plot):
        channel, method, properties, body = plot_request(plot)
        plot_consumer.plot_callback(channel, method, properties, body)

        assert_replied(channel, {"computed by": PLOT_METHODS[plot]})

    @pytest.mark.parametrize("plot", PLOT_METHODS)
    def test_failing_plot_request_is_answered_with_the_empty_result_of_its_plot(
            self, api_supreme, plot_consumer, plot_service, plot):
        getattr(plot_service, PLOT_METHODS[plot]).side_effect = RuntimeError("no experiment")

        channel, method, properties, body = plot_request(plot)
        plot_consumer.plot_callback(channel, method, properties, body)

        assert_replied(channel, api_supreme.EMPTY_PLOT_RESULTS[plot])

    def test_unknown_plot_request_is_answered_with_an_empty_result(self, plot_consumer):
        channel, method, properties, body = plot_request("no_such_plot")
        plot_consumer.plot_callback(channel, method, properties, body)

        assert_replied(channel, {})


class TestMalformedPlotRequests:
    @pytest.mark.parametrize("body", MALFORMED_PLOT_BODIES.values(), ids=MALFORMED_PLOT_BODIES.keys())
    def test_malformed_plot_request_is_answered_with_an_empty_result(self, plot_consumer, body):
        channel, method, properties, body = raw_request(body)
        plot_consumer.plot_callback(channel, method, properties, body)

        assert_replied(channel, {})

    @pytest.mark.parametrize("plot", PLOT_METHODS)
    def test_plot_request_without_payload_is_answered_with_the_empty_result_of_its_plot(
            self, api_supreme, plot_consumer, plot):
        channel, method, properties, body = request({"plot": plot})
        plot_consumer.plot_callback(channel, method, properties, body)

        assert_replied(channel, api_supreme.EMPTY_PLOT_RESULTS[plot])

    def test_plot_request_without_reply_to_is_acknowledged_and_not_answered(self, plot_consumer, caplog):
        channel, method, properties, body = plot_request("contour", reply_to=None)
        with caplog.at_level(logging.WARNING):
            plot_consumer.plot_callback(channel, method, properties, body)

        channel.basic_publish.assert_not_called()
        assert_acknowledged(channel)
        assert len([record for record in caplog.records if record.levelno >= logging.WARNING]) == 1

    def test_plot_thread_keeps_answering_after_requests_that_are_malformed_or_have_no_reply_to(self, plot_consumer):
        malformed = raw_request(b"not json")
        without_reply_to = plot_request("contour", reply_to=None)
        valid = plot_request("contour")
        deliveries = [malformed, without_reply_to, valid]
        channel = plot_consumer.channel
        channel._consumer_infos = {"consumer-1": object()}

        def process_data_events(*args, **kwargs):
            """One delivery per call, as the connection's event loop makes them; the loop ends with no consumers."""
            if deliveries:
                consumed_queues(channel)[PLOT_QUEUE](*deliveries.pop(0))
            else:
                channel._consumer_infos = {}

        channel.connection.process_data_events.side_effect = process_data_events

        plot_consumer.run()

        assert_replied(malformed[0], {})
        without_reply_to[0].basic_publish.assert_not_called()
        assert_acknowledged(without_reply_to[0])
        assert_replied(valid[0], {"computed by": "calculate_contour"})


class TestPlotRequestsHaveAConnectionOfTheirOwn:
    def test_plot_queue_is_consumed_on_another_connection_than_start_status_stop_and_download(
            self, connections, consumer, plot_consumer):
        consumer.run()
        plot_consumer.run()

        queues_per_channel = [consumed_queues(connection.channel.return_value) for connection in connections]
        assert sorted(sorted(queues) for queues in queues_per_channel) == [sorted(OTHER_QUEUES), [PLOT_QUEUE]]

    def test_plot_queue_is_consumed_by_the_plot_callback(self, connections, consumer, plot_consumer):
        plot_consumer.run()

        consumed = {queue: callback for connection in connections
                    for queue, callback in consumed_queues(connection.channel.return_value).items()}
        assert consumed == {PLOT_QUEUE: plot_consumer.plot_callback}


class TestStopRequest:
    @pytest.mark.parametrize("state, stops, status", [
        (MainThread.State.RUNNING, 1, {"main process": True, "status": "running"}),
        (MainThread.State.IDLE, 0, {"main process": False, "status": "none"}),
    ], ids=["an experiment runs", "nothing runs"])
    def test_stop_request_asks_an_experiment_to_stop_only_while_it_runs_and_replies_with_the_status(self, consumer, state, stops, status):
        consumer.MAIN_THREAD.state = state
        channel, method, properties, body = request({})

        consumer.main_stop(channel, method, properties, body)

        assert len(consumer.MAIN_THREAD.stops) == stops
        assert_replied(consumer.channel, {"MAIN_PROCESS": status})
