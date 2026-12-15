from typing import List

import pytest

import stop_condition.stop_condition
import stop_condition.stop_condition_validator


@pytest.fixture
def get_time_limit_description():
    def _get_time_limit_description(max_run_time: float) -> dict:
        """The `StopCondition` block of a description with one time-based stop condition"""
        return {"Instance": {"TimeBasedSC": {"Name": "time", "Type": "time_based",
                                             "Parameters": {"MaxRunTime": max_run_time, "TimeUnit": "seconds"}}},
                "StopConditionTriggerLogic": {"Expression": "time",
                                              "InspectionParameters": {"RepetitionPeriod": 1, "TimeUnit": "seconds"}}}
    yield _get_time_limit_description


@pytest.fixture
def published(monkeypatch) -> List[dict]:
    """Records the messages that the stop conditions and the validator publish, in place of the event service"""
    messages = []

    def record(exchange: str, routing_key: str, body):
        messages.append({"exchange": exchange, "routing_key": routing_key, "body": body})

    monkeypatch.setattr(stop_condition.stop_condition, "publish", record)
    monkeypatch.setattr(stop_condition.stop_condition_validator, "publish", record)
    return messages
