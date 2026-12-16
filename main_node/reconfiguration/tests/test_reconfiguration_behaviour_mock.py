import copy
from typing import Mapping

import pytest

from configuration_selection.model.candidate_selector.random_multi_point import RandomMultiPoint
from core_entities.configuration import Configuration
from core_entities.experiment import Experiment
from default_config_handler.default_configuration_handler_orchestrator import DefaultConfigHandlerOrchestrator
from stop_condition.stop_condition_selector import StopConditionSelector
from reconfiguration.reconfiguration_behaviour_mock import ReconfigurationBehaviourMock

ATTRIBUTES_ACTION = {"attributes": "Predictor", "description": {"WindowSize": 0.5}}
VARIANT_ACTION = {"vp": "CandidateSelector",
                  "description": {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}}


def _mock_with(make_reconf_module, description_changes: Mapping):
    """The reconfiguration module of an experiment whose description has these top-level blocks replaced, its
    ConfigurationSelection and its behaviour mock"""
    description_changes = copy.deepcopy(description_changes)
    reconf_module, cs = make_reconf_module(description_changes=description_changes)
    selector = StopConditionSelector(reconf_module.executor.registry)
    selector.launch_stop_condition_threads(reconf_module.experiment.unique_id, reconf_module.experiment)
    return reconf_module, cs, ReconfigurationBehaviourMock(reconf_module, cs, selector)


def _mock_with_reconfigurations(make_reconf_module, reconfigurations: Mapping):
    """`_mock_with` the given `Reconfiguration` block"""
    return _mock_with(make_reconf_module, {"Reconfiguration": reconfigurations})


def _measure(experiment: Experiment):
    """Add a measured configuration, with the parameters of the experiment's default configuration, to the list that the
    `AfterDefault` trigger counts"""
    default_configuration = DefaultConfigHandlerOrchestrator().get_default_configuration_handler(experiment).get_default_configuration()
    experiment.measured_configurations.append(Configuration(default_configuration.parameters, Configuration.Type.TEST, experiment.unique_id))


def _time_based_stop_condition(max_run_time_in_s: int) -> Mapping:
    return {"Instance": {"TimeBasedSC": {"Parameters": {"MaxRunTime": max_run_time_in_s, "TimeUnit": "seconds"},
                                         "Type": "time_based", "Name": "t"}},
            "StopConditionTriggerLogic": {"Expression": "t",
                                          "InspectionParameters": {"RepetitionPeriod": 1, "TimeUnit": "seconds"}}}


class TestTimeLeftTrigger:
    """The `TimeLeft` action of the behaviour mock fires when a time-based stop condition of its own experiment has less than
    `time` seconds left."""

    TIME_LEFT_ACTION = {"TimeLeft": {"time": 20, "vp": "StopCondition", "description": _time_based_stop_condition(1000)}}

    def _experiment_with_stop_conditions(self, make_reconf_module, max_run_time_in_s: int):
        """The reconfiguration module of an experiment that runs a time-based stop condition, and its behaviour mock"""
        reconf_module, _, mock = _mock_with(make_reconf_module, {"StopCondition": _time_based_stop_condition(max_run_time_in_s),
                                                                 "Reconfiguration": self.TIME_LEFT_ACTION})
        return reconf_module, mock

    def test_fires_on_the_time_left_of_its_own_experiment(self, make_reconf_module):
        _, mock_with_time_left = self._experiment_with_stop_conditions(make_reconf_module, max_run_time_in_s=1000)
        _, mock_running_out_of_time = self._experiment_with_stop_conditions(make_reconf_module, max_run_time_in_s=10)

        mock_with_time_left.new_configuration_measured(None)
        mock_running_out_of_time.new_configuration_measured(None)

        assert mock_with_time_left.reconfiguration_action_amount == 0
        assert mock_running_out_of_time.reconfiguration_action_amount == 1

    def test_fires_on_the_stop_conditions_that_a_reconfiguration_made(self, make_reconf_module):
        reconf_module, mock = self._experiment_with_stop_conditions(make_reconf_module, max_run_time_in_s=1000)
        reconf_module.change_variant("StopCondition", _time_based_stop_condition(10))
        reconf_module.check_for_reconfiguration()

        mock.new_configuration_measured(None)

        assert mock.reconfiguration_action_amount == 1


class TestTriggers:

    def test_after_default_fires_on_the_first_configuration_after_the_default_one_only(self, make_reconf_module):
        reconf_module, _, mock = _mock_with_reconfigurations(make_reconf_module, {"AfterDefault": VARIANT_ACTION})
        _measure(reconf_module.experiment)  # the default configuration

        amounts = []
        for _ in range(2):
            _measure(reconf_module.experiment)
            mock.new_configuration_measured(None)
            amounts.append(mock.reconfiguration_action_amount)

        assert amounts == [1, 1]

    def test_new_configuration_fires_on_every_configuration(self, make_reconf_module):
        _, _, mock = _mock_with_reconfigurations(make_reconf_module, {"NewConfiguration": VARIANT_ACTION})

        for _ in range(3):
            mock.new_configuration_measured(None)

        assert mock.reconfiguration_action_amount == 3

    def test_after_x_configurations_fires_on_every_xth_configuration(self, make_reconf_module):
        _, _, mock = _mock_with_reconfigurations(make_reconf_module, {"AfterXConfigurations": {**VARIANT_ACTION, "amount": 2}})

        amounts = []
        for _ in range(4):
            mock.new_configuration_measured(None)
            amounts.append(mock.reconfiguration_action_amount)

        assert amounts == [0, 1, 1, 2]

    def test_triggers_of_the_same_type_are_told_apart_by_their_suffix(self, make_reconf_module):
        _, _, mock = _mock_with_reconfigurations(make_reconf_module, {"AfterXConfigurations_0": {**VARIANT_ACTION, "amount": 1},
                                                                     "AfterXConfigurations_1": {**VARIANT_ACTION, "amount": 2}})

        mock.new_configuration_measured(None)
        mock.new_configuration_measured(None)

        assert mock.reconfiguration_action_amount == 3


class TestActions:

    def test_attributes_action_reaches_the_component_once_applied(self, make_reconf_module):
        reconf_module, cs, mock = _mock_with_reconfigurations(make_reconf_module, {"AfterXConfigurations": {**ATTRIBUTES_ACTION, "amount": 1}})

        mock.new_configuration_measured(None)
        assert cs.predictor.window_size == 1.0
        assert reconf_module.check_for_reconfiguration() is True

        assert cs.predictor.window_size == 0.5

    def test_variant_action_reaches_the_component_once_applied(self, make_reconf_module):
        reconf_module, cs, mock = _mock_with_reconfigurations(make_reconf_module, {"AfterXConfigurations": {**VARIANT_ACTION, "amount": 1}})

        mock.new_configuration_measured(None)
        models_before = list(cs.predictor.mapping_region_model.values())
        assert models_before and not any(isinstance(model.candidate_selector, RandomMultiPoint) for model in models_before)
        assert reconf_module.check_for_reconfiguration() is True

        assert all(isinstance(model.candidate_selector, RandomMultiPoint) for model in cs.predictor.mapping_region_model.values())


class TestMalformedBlock:

    @pytest.mark.parametrize("reconfigurations, named", [
        ({"Sometimes": ATTRIBUTES_ACTION}, "Sometimes"),
        ({"AfterDefault": {"description": {"WindowSize": 0.5}}}, "AfterDefault"),
    ], ids=["unknown trigger", "action without vp and attributes"])
    def test_block_that_cannot_run_is_refused_when_the_mock_is_built(self, make_reconf_module, reconfigurations, named):
        with pytest.raises(ValueError, match=named):
            _mock_with_reconfigurations(make_reconf_module, reconfigurations)
