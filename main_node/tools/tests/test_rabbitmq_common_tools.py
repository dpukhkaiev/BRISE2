import logging
from unittest.mock import MagicMock

import pytest

import tools.rabbitmq_common_tools as common
from configuration_selection.configuration_selection import ConfigurationSelection
from reconfiguration.reconfiguration_module import ReconfigurationModule
from repeater.repeater_selector import RepeaterOrchestration
from stop_condition.stop_condition import StopCondition
from stop_condition.stop_condition_validator import EventServiceConnection as ValidatorConnection
from WorkerServiceClient.WSClient_events import WSClient

EXPERIMENT_ID = "experiment-1"
CRASH_EXCHANGE = "experiment_crash_exchange"
LISTENERS = {
    "stop condition": StopCondition._EventServiceConnection,
    "stop condition validator": ValidatorConnection,
    "repeater": RepeaterOrchestration._EventServiceConnection,
    "configuration selection": ConfigurationSelection._EventServiceConnection,
    "reconfiguration": ReconfigurationModule._EventServiceConnection,
    "workers' client": WSClient._EventServiceConnection,
}


class Crash(Exception):
    """The failure a test makes a thread raise."""


def raise_crash(*args, **kwargs):
    raise Crash("the disk is full")


class TestRunAndReportCrash:
    def test_target_that_returns_is_called_with_its_arguments_and_reports_nothing(self, crash_reports):
        calls = []

        common.run_and_report_crash(EXPERIMENT_ID, lambda *args: calls.append(args), 1, "two")

        assert calls == [(1, "two")]
        assert crash_reports == []

    def test_target_that_raises_reports_its_crash_to_its_experiment_and_the_exception_propagates(self, crash_reports):
        with pytest.raises(Crash):
            common.run_and_report_crash(EXPERIMENT_ID, raise_crash)

        assert len(crash_reports) == 1
        exchange, routing_key, body = crash_reports[0]
        assert (exchange, routing_key) == (CRASH_EXCHANGE, EXPERIMENT_ID)
        assert "Crash" in body and "the disk is full" in body

    def test_failing_report_is_logged_and_the_exception_of_the_target_propagates(self, monkeypatch, caplog):
        report_error = ConnectionError("broker is down")

        def failing_publish(exchange, routing_key, body):
            raise report_error

        monkeypatch.setattr(common, "publish", failing_publish)

        with caplog.at_level(logging.ERROR), pytest.raises(Crash):
            common.run_and_report_crash(EXPERIMENT_ID, raise_crash)

        assert any(record.exc_info and record.exc_info[1] is report_error for record in caplog.records)


class TestDeleteQueues:
    def test_every_named_queue_is_deleted_on_a_connection_of_its_own_which_is_closed(self, fake_event_service):
        common.delete_queues(["queue-1", "queue-2"])

        deleted = [call.kwargs["queue"] for call in fake_event_service.channel.return_value.queue_delete.call_args_list]
        assert deleted == ["queue-1", "queue-2"]
        fake_event_service.close.assert_called_once()

    def test_failing_deletion_raises_after_the_connection_is_closed(self, fake_event_service):
        deletion_error = ConnectionError("broker is down")
        fake_event_service.channel.return_value.queue_delete.side_effect = deletion_error

        with pytest.raises(ConnectionError) as raised:
            common.delete_queues(["queue-1"])

        assert raised.value is deletion_error
        fake_event_service.close.assert_called_once()


class TestRabbitMQConnection:
    def test_callback_that_raises_is_reported_and_ends_the_listener_with_its_exception(self, fake_event_service, crash_reports):
        listener = common.RabbitMQConnection("listener", EXPERIMENT_ID)
        fake_event_service.channel.return_value.connection.process_data_events.side_effect = raise_crash

        with pytest.raises(Crash):
            listener.run()

        assert [(exchange, routing_key) for exchange, routing_key, _ in crash_reports] == [(CRASH_EXCHANGE, EXPERIMENT_ID)]
        fake_event_service.close.assert_called_once()

    def test_listener_that_is_stopped_reports_nothing_and_closes_its_connection(self, fake_event_service, crash_reports):
        listener = common.RabbitMQConnection("listener", EXPERIMENT_ID)
        fake_event_service.channel.return_value.connection.process_data_events.side_effect = lambda **kwargs: listener.stop()

        listener.run()

        assert crash_reports == []
        fake_event_service.close.assert_called_once()

    @pytest.mark.parametrize("listener_class", LISTENERS.values(), ids=LISTENERS.keys())
    def test_listener_of_a_component_reports_its_crash_to_the_experiment_of_the_component(
            self, listener_class, fake_event_service, crash_reports):
        owner = MagicMock()
        owner.experiment_id = EXPERIMENT_ID
        owner.experiment.unique_id = EXPERIMENT_ID
        listener = listener_class(owner)
        fake_event_service.channel.return_value.connection.process_data_events.side_effect = raise_crash

        with pytest.raises(Crash):
            listener.run()

        assert [(exchange, routing_key) for exchange, routing_key, _ in crash_reports] == [(CRASH_EXCHANGE, EXPERIMENT_ID)]
