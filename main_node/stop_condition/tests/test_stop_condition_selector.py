import math
import time

from typing import List, Tuple

import pytest

from core_entities.experiment import Experiment
from core_entities.search_space import get_search_space_record
from reconfiguration.effector import Effector, EffectorRegistry
from stop_condition.stop_condition_selector import StopConditionSelector


def launch_time_limit(get_experiment, get_time_limit_description, max_run_time: float) -> Tuple[Experiment, StopConditionSelector, Effector]:
    """Launch the stop conditions of an experiment with one time limit; return the experiment, the selector and the
    effector that replaces the stop conditions"""
    description, search_space = get_experiment(0)
    description["StopCondition"] = get_time_limit_description(max_run_time)
    experiment = Experiment(description, search_space)
    registry = EffectorRegistry()
    selector = StopConditionSelector(registry)
    selector.launch_stop_condition_threads(experiment.unique_id, experiment)
    (effector,) = registry.matching("StopCondition", None)
    return experiment, selector, effector


def deliver_last_message(selector: StopConditionSelector, published: List[dict]):
    """Hand the last published decision to the selector's validator, as its connection does"""
    selector.stop_condition_validator.validate_conditions(None, None, None, published[-1]["body"].encode())


def stops(published: List[dict]) -> List[str]:
    """The routing keys of the published stop messages"""
    return [message["routing_key"] for message in published if message["exchange"] == "stop_experiment_exchange"]


class TestStopConditionSelector:

    def test_launching_the_stop_conditions_of_an_experiment_leaves_those_of_another_one_running(self, get_experiment):
        first_experiment = Experiment(*get_experiment(0))
        second_experiment = Experiment(*get_experiment(0))
        first_selector = StopConditionSelector(EffectorRegistry())
        second_selector = StopConditionSelector(EffectorRegistry())
        first_stop_conditions = first_selector.launch_stop_condition_threads(first_experiment.unique_id, first_experiment)
        first_validator = first_selector.stop_condition_validator

        second_selector.launch_stop_condition_threads(second_experiment.unique_id, second_experiment)

        assert first_selector.stop_conditions == first_stop_conditions
        assert first_selector.stop_condition_validator is first_validator
        assert all(stop_condition.active for stop_condition in first_stop_conditions)
        assert first_validator.active

    def test_time_limit_counts_from_the_launch_also_after_the_stop_conditions_were_replaced(self, get_experiment, get_time_limit_description):
        _, selector, effector = launch_time_limit(get_experiment, get_time_limit_description, 3600)
        time.sleep(0.4)

        effector.change(get_time_limit_description(0.3))
        (time_based,) = selector.stop_conditions
        time_based.is_finish()

        assert time_based.decision is True

    def test_validator_ignores_the_decision_of_a_replaced_stop_condition_and_takes_one_of_its_own(
            self, get_experiment, get_time_limit_description, published):
        experiment, selector, effector = launch_time_limit(get_experiment, get_time_limit_description, 3600)
        (replaced,) = selector.stop_conditions
        effector.change(get_time_limit_description(3600))
        (current,) = selector.stop_conditions

        replaced.update_expression(replaced.stop_condition_type, True)
        deliver_last_message(selector, published)
        assert stops(published) == []

        current.update_expression(current.stop_condition_type, True)
        deliver_last_message(selector, published)
        assert stops(published) == [experiment.unique_id]


class TestStopConditionThatCannotBeBuilt:

    def test_adaptive_stop_condition_on_an_infinite_search_space_raises_instead_of_requesting_a_stop(
            self, get_experiment, get_time_limit_description, published):
        experiment, _, effector = launch_time_limit(get_experiment, get_time_limit_description, 3600)
        assert not math.isfinite(experiment.search_space.size)
        experiment.database.write_one_record("Search_space", get_search_space_record(experiment.search_space, experiment.unique_id))
        adaptive = get_time_limit_description(3600)
        adaptive["Instance"] = {"AdaptiveSC": {"Name": "time", "Type": "adaptive", "Parameters": {"SearchSpacePercentage": 50}}}

        with pytest.raises(ValueError):
            effector.change(adaptive)

        assert stops(published) == []
