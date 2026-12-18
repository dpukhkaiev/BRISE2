from typing import Callable, Tuple
from unittest.mock import MagicMock

import pytest

import stop_condition.stop_condition_validator
from core_entities.experiment import Experiment
from reconfiguration.effector import EffectorRegistry
from stop_condition.stop_condition_selector import StopConditionSelector
from stop_condition.stop_condition_validator import StopConditionValidator

CRASH_EXCHANGE = "experiment_crash_exchange"
# the period of a stop condition's evaluation, which reads the experiment's state once per period
EVALUATION_PERIOD = 0.05


class Crash(Exception):
    """The failure a test makes a database raise."""


def failing_database() -> MagicMock:
    database = MagicMock()
    database.get_last_record_by_experiment_id.side_effect = Crash("the database is gone")
    return database


def quickly_evaluated(description: dict) -> dict:
    description["StopConditionTriggerLogic"]["InspectionParameters"]["RepetitionPeriod"] = EVALUATION_PERIOD
    return description


def start_stop_condition(get_experiment, get_time_limit_description, monkeypatch) -> Tuple[str, Callable]:
    """Starts the threads of a time-based stop condition whose database fails; returns its experiment's id and what stops them"""
    description, search_space = get_experiment(0)
    description["StopCondition"] = quickly_evaluated(get_time_limit_description(3600))
    experiment = Experiment(description, search_space)
    selector = StopConditionSelector(EffectorRegistry())
    (stop_condition,) = selector.launch_stop_condition_threads(experiment.unique_id, experiment)
    stop_condition.database = failing_database()
    stop_condition.start_threads()

    def stop():
        stop_condition.stop_threads()
        stop_condition.connection_thread.stop()
    return experiment.unique_id, stop


def start_validator(get_experiment, get_time_limit_description, monkeypatch) -> Tuple[str, Callable]:
    """Starts the threads of a validator whose database fails; returns its experiment's id and what stops them"""
    monkeypatch.delenv("TEST_MODE", raising=False)  # the validator starts its threads
    monkeypatch.setattr(stop_condition.stop_condition_validator, "MongoDB", lambda *args, **kwargs: failing_database())
    validator = StopConditionValidator("experiment-1", quickly_evaluated(get_time_limit_description(3600)), generation=1)
    return "experiment-1", validator.stop_threads


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
class TestCrashOfAnEvaluationThread:
    @pytest.mark.parametrize("start", [start_stop_condition, start_validator], ids=["stop condition", "validator"])
    def test_crash_of_an_evaluation_thread_is_reported_to_its_experiment(
            self, start, get_experiment, get_time_limit_description, fake_event_service, crash_reports, wait_until, monkeypatch):
        experiment_id, stop = start(get_experiment, get_time_limit_description, monkeypatch)
        try:
            assert wait_until(lambda: crash_reports)
        finally:
            stop()

        assert [(exchange, routing_key) for exchange, routing_key, _ in crash_reports] == [(CRASH_EXCHANGE, experiment_id)]
        assert "Crash" in crash_reports[0][2] and "the database is gone" in crash_reports[0][2]
