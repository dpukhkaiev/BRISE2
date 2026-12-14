import copy
from typing import Mapping

from stop_condition.stop_condition_selector import StopConditionSelector
from reconfiguration.reconfiguration_behaviour_mock import ReconfigurationBehaviourMock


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
        """The reconfiguration module of an experiment that runs a time-based stop condition, its selector and its behaviour mock"""
        reconf_module, cs = make_reconf_module(description_changes={"StopCondition": _time_based_stop_condition(max_run_time_in_s),
                                                                    "Reconfiguration": copy.deepcopy(self.TIME_LEFT_ACTION)})
        selector = StopConditionSelector(reconf_module.executor.registry)
        selector.launch_stop_condition_threads(reconf_module.experiment.unique_id, reconf_module.experiment)
        mock = ReconfigurationBehaviourMock(reconf_module, cs, selector)
        return reconf_module, selector, mock

    def test_fires_on_the_time_left_of_its_own_experiment(self, make_reconf_module):
        _, _, mock_with_time_left = self._experiment_with_stop_conditions(make_reconf_module, max_run_time_in_s=1000)
        _, _, mock_running_out_of_time = self._experiment_with_stop_conditions(make_reconf_module, max_run_time_in_s=10)

        mock_with_time_left.new_configuration_measured(None)
        mock_running_out_of_time.new_configuration_measured(None)

        assert mock_with_time_left.reconfiguration_action_amount == 0
        assert mock_running_out_of_time.reconfiguration_action_amount == 1

    def test_fires_on_the_stop_conditions_that_a_reconfiguration_made(self, make_reconf_module):
        reconf_module, _, mock = self._experiment_with_stop_conditions(make_reconf_module, max_run_time_in_s=1000)
        reconf_module.change_variant("StopCondition", _time_based_stop_condition(10))
        reconf_module.check_for_reconfiguration()

        mock.new_configuration_measured(None)

        assert mock.reconfiguration_action_amount == 1
