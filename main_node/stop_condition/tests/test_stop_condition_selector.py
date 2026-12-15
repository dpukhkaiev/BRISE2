import time

from core_entities.experiment import Experiment
from reconfiguration.effector import EffectorRegistry
from stop_condition.stop_condition_selector import StopConditionSelector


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
        experiment = Experiment(*get_experiment(0))
        experiment.description["StopCondition"] = get_time_limit_description(3600)
        registry = EffectorRegistry()
        selector = StopConditionSelector(registry)
        selector.launch_stop_condition_threads(experiment.unique_id, experiment)
        time.sleep(0.4)

        (effector,) = registry.matching("StopCondition", None)
        effector.change(get_time_limit_description(0.3))
        (time_based,) = selector.stop_conditions
        time_based.is_finish()

        assert time_based.decision is True
