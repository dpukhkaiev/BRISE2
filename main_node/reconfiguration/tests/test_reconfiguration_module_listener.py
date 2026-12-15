import copy
import json
from typing import Optional

import pika
import pytest

from reconfiguration.reconfiguration_module import ReconfigurationModule


UNKNOWN_EVENT = {"type": "unknown", "data": {}}


def window_size_event(window_size: float) -> dict:
    return {"type": "attributes", "data": {"vp": "Predictor", "new_attributes": {"WindowSize": window_size}}}


def properties_of(correlation_id: Optional[str] = "request-1", reply_to: Optional[str] = "client-queue") -> pika.BasicProperties:
    return pika.BasicProperties(correlation_id=correlation_id, reply_to=reply_to)


def receive(reconf_module: ReconfigurationModule, channel, properties: pika.BasicProperties, body):
    """Deliver the message to the listener's callback, as the connection does"""
    if not isinstance(body, bytes):
        body = json.dumps(body).encode()
    reconf_module.request_change(channel, None, properties, body)


class TestReplies:
    """The listener answers a message that has a reply queue once it has checked the request"""

    def test_accepted_request_is_answered_under_the_correlation_id_and_waits_for_the_apply(self, reconf_module, cs, channel):
        receive(reconf_module, channel, properties_of("request-1", "client-queue"), window_size_event(0.5))

        assert channel.published == [{"exchange": "", "routing_key": "client-queue", "correlation_id": "request-1",
                                      "body": {"status": "accepted"}}]
        assert cs.predictor.window_size == 1.0
        assert reconf_module.check_for_reconfiguration() is True
        assert cs.predictor.window_size == 0.5

    @pytest.mark.parametrize("body, reason", [
        (b"this is not json", "Expecting value"),
        (UNKNOWN_EVENT, "Unknown event type 'unknown'"),
        ({"type": "attributes", "data": {"vp": "Predictor"}}, "new_attributes"),
        ([window_size_event(0.5), UNKNOWN_EVENT], "Unknown event type 'unknown'"),
    ], ids=["not json", "unknown type", "missing key", "list with one rejected event"])
    def test_rejected_request_is_answered_with_the_reason_and_changes_nothing(self, reconf_module, cs, channel, body, reason):
        description_before = copy.deepcopy(reconf_module._new_experiment_description)

        receive(reconf_module, channel, properties_of("request-1", "client-queue"), body)

        assert len(channel.published) == 1
        reply = channel.published[0]
        assert reply["routing_key"] == "client-queue" and reply["correlation_id"] == "request-1"
        assert reply["body"]["status"] == "rejected"
        assert reason in reply["body"]["msg"]
        assert reconf_module._new_experiment_description == description_before
        assert reconf_module.check_for_reconfiguration() is False

    def test_listener_takes_the_next_message_after_a_rejected_one(self, reconf_module, cs, channel):
        receive(reconf_module, channel, properties_of("request-1"), UNKNOWN_EVENT)
        receive(reconf_module, channel, properties_of("request-2"), window_size_event(0.5))

        assert [reply["body"]["status"] for reply in channel.published] == ["rejected", "accepted"]
        assert reconf_module.check_for_reconfiguration() is True
        assert cs.predictor.window_size == 0.5

    @pytest.mark.parametrize("body", [window_size_event(0.5), UNKNOWN_EVENT], ids=["accepted", "rejected"])
    def test_message_without_a_reply_queue_gets_no_reply(self, reconf_module, cs, channel, body):
        receive(reconf_module, channel, properties_of("request-1", reply_to=None), body)

        assert channel.published == []


class TestApplyEvent:
    """An apply reports its outcome to the dashboard as a `reconfiguration` event"""

    def test_applied_event_names_the_batches_the_apply_took(self, reconf_module, cs, channel, api_events):
        receive(reconf_module, channel, properties_of("request-1"), window_size_event(0.5))
        receive(reconf_module, channel, properties_of("request-2"),
                {"type": "variant", "data": {"vp": "CandidateSelector", "new_feature": {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}}})
        assert api_events == []

        reconf_module.check_for_reconfiguration()

        assert len(api_events) == 1
        message_type, message_subtype, parameters = api_events[0]
        assert (message_type, message_subtype) == ("reconfiguration", "applied")
        assert parameters["batch_ids"] == ["request-1", "request-2"]
        assert [change["vp"] for change in parameters["changes"]] == ["Predictor_Attributes", "CandidateSelector"]

    def test_batch_whose_request_a_later_batch_replaced_is_reported_as_applied(self, reconf_module, cs, channel, api_events):
        receive(reconf_module, channel, properties_of("request-1"), window_size_event(0.5))
        receive(reconf_module, channel, properties_of("request-2"), window_size_event(0.7))

        reconf_module.check_for_reconfiguration()

        assert cs.predictor.window_size == 0.7
        assert api_events[0][2]["batch_ids"] == ["request-1", "request-2"]

    def test_request_made_in_process_is_reported_without_a_batch_id(self, reconf_module, cs, channel, api_events):
        # A message applied before, whose batch id the in-process request must not take over
        receive(reconf_module, channel, properties_of("request-1"), window_size_event(0.7))
        reconf_module.check_for_reconfiguration()

        reconf_module.change_attributes("Predictor", {"WindowSize": 0.5})
        reconf_module.check_for_reconfiguration()

        assert len(api_events) == 2
        assert api_events[1][1] == "applied"
        assert api_events[1][2]["batch_ids"] == []
        assert [change["vp"] for change in api_events[1][2]["changes"]] == ["Predictor_Attributes"]

    def test_rejected_message_is_not_reported_with_the_next_apply(self, reconf_module, cs, channel, api_events):
        receive(reconf_module, channel, properties_of("request-1"), UNKNOWN_EVENT)
        receive(reconf_module, channel, properties_of("request-2"), window_size_event(0.5))

        reconf_module.check_for_reconfiguration()

        assert api_events[0][2]["batch_ids"] == ["request-2"]

    def test_nothing_is_reported_when_no_request_is_pending(self, reconf_module, api_events):
        assert reconf_module.check_for_reconfiguration() is False

        assert api_events == []

    def test_failed_apply_is_reported_with_the_error_and_still_raises(self, reconf_module, cs, channel, api_events):
        # The sampling strategy takes exactly one feature
        two_samplers = {"MersenneTwister": {"Seed": 1, "Type": "mersenne_twister"}, "Sobol": {"Seed": 1, "Type": "sobol"}}
        receive(reconf_module, channel, properties_of("request-1"),
                {"type": "variant", "data": {"vp": "SamplingStrategy", "new_feature": two_samplers}})

        with pytest.raises(AssertionError):
            reconf_module.check_for_reconfiguration()

        assert len(api_events) == 1
        message_type, message_subtype, parameters = api_events[0]
        assert (message_type, message_subtype) == ("reconfiguration", "failed")
        assert parameters["batch_ids"] == ["request-1"]
        assert [change["vp"] for change in parameters["changes"]] == ["SamplingStrategy"]
        assert parameters["error"].startswith("AssertionError")

        # The failed batch is not reported again by the next apply
        reconf_module.change_attributes("Predictor", {"WindowSize": 0.5})
        reconf_module.check_for_reconfiguration()
        assert api_events[1][1] == "applied"
        assert api_events[1][2]["batch_ids"] == []
