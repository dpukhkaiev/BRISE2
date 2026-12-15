import pytest


@pytest.fixture
def get_time_limit_description():
    def _get_time_limit_description(max_run_time: float) -> dict:
        """The `StopCondition` block of a description with one time-based stop condition"""
        return {"Instance": {"TimeBasedSC": {"Name": "time", "Type": "time_based",
                                             "Parameters": {"MaxRunTime": max_run_time, "TimeUnit": "seconds"}}},
                "StopConditionTriggerLogic": {"Expression": "time",
                                              "InspectionParameters": {"RepetitionPeriod": 1, "TimeUnit": "seconds"}}}
    yield _get_time_limit_description
