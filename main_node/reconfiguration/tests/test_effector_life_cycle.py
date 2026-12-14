import copy
from typing import Mapping

from configuration_selection.configuration_selection import ConfigurationSelection
from configuration_selection.model.surrogate.model_mock import ModelMock
from configuration_selection.model.surrogate.sklearn_wrapper import SklearnWrapper
from configuration_selection.model.surrogate.tree_parzen_estimator import TreeParzenEstimator
from stop_condition.stop_condition_selector import StopConditionSelector
from stop_condition.time_based import TimeBased

LINEAR_REGRESSION = {"Instance": {"LinearRegression": {"MultiObjective": False,
                                                       "Type": "sklearn_model_wrapper",
                                                       "Class": "sklearn.linear_model.LinearRegression"}}}
MODEL_MOCK = {"Instance": {"ModelMock": {"MultiObjective": True, "Type": "model_mock"}}}


def _models(configuration_selection: ConfigurationSelection):
    return list(configuration_selection.predictor.mapping_region_model.values())


def _surrogates(configuration_selection: ConfigurationSelection, model_name: str = None):
    return [surrogate for model in _models(configuration_selection)
            if model_name is None or model.model_name == model_name
            for surrogate in model.mapping_surrogate_objective]


def _time_based_stop_condition(max_run_time_in_s: int) -> Mapping:
    return {"Instance": {"TimeBasedSC": {"Parameters": {"MaxRunTime": max_run_time_in_s, "TimeUnit": "seconds"},
                                         "Type": "time_based", "Name": "t"}},
            "StopConditionTriggerLogic": {"Expression": "t",
                                          "InspectionParameters": {"RepetitionPeriod": 1, "TimeUnit": "seconds"}}}


class TestEffectorsPerExperiment:

    def test_change_after_a_change_of_the_predictor_reaches_the_models_of_the_new_predictor(self, make_reconf_module):
        reconf_module, cs = make_reconf_module()
        old_predictor = cs.predictor
        predictor_description = copy.deepcopy(reconf_module.experiment.description["ConfigurationSelection"]["Predictor"])
        predictor_description["WindowSize"] = 0.5
        reconf_module.change_variant("Predictor", predictor_description)
        reconf_module.check_for_reconfiguration()
        assert cs.predictor is not old_predictor

        reconf_module.change_variant("Surrogate", LINEAR_REGRESSION)
        reconf_module.check_for_reconfiguration()

        assert all(isinstance(surrogate, SklearnWrapper) for surrogate in _surrogates(cs))
        assert all(isinstance(surrogate, TreeParzenEstimator) for model in old_predictor.mapping_region_model.values()
                   for surrogate in model.mapping_surrogate_objective)

    def test_change_of_an_experiment_does_not_reach_the_components_of_another_experiment(self, make_reconf_module):
        _, first_cs = make_reconf_module()
        second_reconf_module, second_cs = make_reconf_module()

        second_reconf_module.change_variant("Surrogate", LINEAR_REGRESSION)
        second_reconf_module.check_for_reconfiguration()

        assert all(isinstance(surrogate, SklearnWrapper) for surrogate in _surrogates(second_cs))
        assert all(isinstance(surrogate, TreeParzenEstimator) for surrogate in _surrogates(first_cs))

    def test_surrogate_change_after_a_model_change_builds_the_surrogate_once(self, make_reconf_module):
        """A change of a model builds its variability points again, and the next change of one must still reach one surrogate builder"""
        reconf_module, cs = make_reconf_module()
        (model,) = _models(cs)
        reconf_module.change_variant("Surrogate", LINEAR_REGRESSION)
        reconf_module.check_for_reconfiguration()
        reconf_module.change_variant("Model", copy.deepcopy(reconf_module.experiment.description["ConfigurationSelection"]["Predictor"]["Model"]))
        reconf_module.check_for_reconfiguration()

        built = []
        get_surrogate = model.surrogate_orchestrator.get_surrogate

        def counting_get_surrogate(*args, **kwargs):
            built.append(1)
            return get_surrogate(*args, **kwargs)

        model.surrogate_orchestrator.get_surrogate = counting_get_surrogate
        reconf_module.change_variant("Surrogate", MODEL_MOCK)
        reconf_module.check_for_reconfiguration()

        assert len(built) == 1
        assert all(isinstance(surrogate, ModelMock) for surrogate in model.mapping_surrogate_objective)

    def test_change_of_all_models_skips_a_model_that_lost_the_variability_point(
            self, make_reconf_module, get_experiment):
        """'Model_0' of test case 2 has the variability points 'Surrogate' and 'Optimizer'. Changed to the compositional model of test case 3,
        it has numbered ones, and a change of 'Surrogate' for all models reaches 'Model_1' only."""
        reconf_module, cs = make_reconf_module(2)
        compositional_description, _ = get_experiment(3)
        reconf_module.change_variant("Model_0", compositional_description["ConfigurationSelection"]["Predictor"]["Model"])
        reconf_module.check_for_reconfiguration()

        reconf_module.change_variant("Surrogate", MODEL_MOCK)
        reconf_module.check_for_reconfiguration()

        assert all(isinstance(surrogate, ModelMock) for surrogate in _surrogates(cs, "Model_1"))
        assert not any(isinstance(surrogate, ModelMock) for surrogate in _surrogates(cs, "Model_0"))


class TestStopConditionsPerExperiment:

    def test_change_of_the_stop_conditions_of_an_experiment_does_not_stop_those_of_another_one(self, make_reconf_module):
        first_reconf_module, _ = make_reconf_module()
        second_reconf_module, _ = make_reconf_module()
        first_selector = StopConditionSelector(first_reconf_module.executor.registry)
        second_selector = StopConditionSelector(second_reconf_module.executor.registry)
        first_selector.launch_stop_condition_threads(first_reconf_module.experiment.unique_id, first_reconf_module.experiment)
        second_selector.launch_stop_condition_threads(second_reconf_module.experiment.unique_id, second_reconf_module.experiment)
        first_stop_conditions = first_selector.stop_conditions

        second_reconf_module.change_variant("StopCondition", _time_based_stop_condition(10))
        second_reconf_module.check_for_reconfiguration()

        assert first_selector.stop_conditions == first_stop_conditions
        assert all(stop_condition.active for stop_condition in first_stop_conditions)
        assert [type(stop_condition) for stop_condition in second_selector.stop_conditions] == [TimeBased]

