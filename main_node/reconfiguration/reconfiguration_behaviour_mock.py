import datetime
import logging

from reconfiguration.reconfiguration_module import ReconfigurationModule
from stop_condition.stop_condition_selector import StopConditionSelector
from stop_condition.time_based import TimeBased

from configuration_selection.configuration_selection import ConfigurationSelection

class ReconfigurationBehaviourMock:
    """This class handles the reconfiguration requests that are specified/mocked in the experiment description

    Reconfiguration behaviour can be specified under the key `Reconfiguration`.
    Direct child keys are the so called "triggers" i.e. the conditions for the reconfiguration to occur.
    Triggers can have more keys to specify the condition further.
    An action must also have a `vp` (variability point) or an `attributes` key, and the `description` of the change.
    Duplicate trigger types can be marked with a suffix `_NUM` to differentiate between them.
    A block with an unknown trigger, or an action with neither key is refused.

    Possible parameters for every action:
    - performAmount (int): How often the action will be performed
    """

    def __init__(self, reconf_module: ReconfigurationModule, cs: ConfigurationSelection, stop_condition_selector: StopConditionSelector):
        self.reconf_module = reconf_module
        self._stop_condition_selector = stop_condition_selector
        self._experiment = reconf_module.experiment
        self._cs = cs

        self._reconfigurations = None
        if "Reconfiguration" in self.reconf_module.experiment.description:
            self._reconfigurations = self.reconf_module.experiment.description["Reconfiguration"]

        # Holds all action functions/triggers for the reconfigurations
        self._reconf_actions = {
            "AfterDefault": self._after_default_conf_trigger,
            "NewConfiguration": lambda action: True,  # Perform every time/on every new conf
            "AfterXConfigurations": self._after_x_confs_trigger,
            "TimeLeft": self._time_left_trigger,
        }

        for trigger, action in (self._reconfigurations or {}).items():
            if trigger.split("_")[0] not in self._reconf_actions:
                raise ValueError(f"Unknown trigger '{trigger}' in the Reconfiguration block. Known triggers: {', '.join(self._reconf_actions)}")
            if "vp" not in action and "attributes" not in action:
                raise ValueError(f"The action of the trigger '{trigger}' has neither a \"vp\" nor an \"attributes\" key: {action}")

        # Data for triggers
        self.__configuration_count = 0
        self.__performed_actions = []

        self.logger = logging.getLogger(__name__)

    @property
    def reconfiguration_action_amount(self):
        return len(self.__performed_actions)

    def new_configuration_measured(self, configuration):
        """Called by main loop after a new configuration has been evaluated. Check for any specified reconfigurations"""
        # No reconfigurations specified
        if self._reconfigurations is None:
            return

        self.__configuration_count += 1

        # Check all specified triggers/actions. The requested changes are one batch
        with self.reconf_module.batch():
            for trigger, action in self._reconfigurations.items():
                # Check how often the action was performed/if it should be performed
                performAmount = action.get("performAmount")
                if performAmount is not None:
                    if len([a for a in self.__performed_actions if a == action]) >= performAmount:
                        continue

                if self._reconf_actions[trigger.split("_")[0]](action) is True:
                    self.__perform_action(action)
                    self.logger.info("Performed reconfiguration action: %s", action)

    def _after_default_conf_trigger(self, action):
        """Perform the action after the default configuration was measured"""
        return len(self._experiment.measured_configurations) < 3  # TODO: Get values that are adapted to all experiments

    def _after_x_confs_trigger(self, action):
        """Perform the action on every `amount` of new configuration"""
        return self.__configuration_count % action["amount"] == 0

    def _time_left_trigger(self, action):
        """Perform the action if a TimeBased SC exists and the time is less than specified in `time`"""
        if action in self.__performed_actions:  # Force "once" behaviour
            return False

        time_threshold = action["time"]
        for sc in [c for c in self._stop_condition_selector.stop_conditions if isinstance(c, TimeBased)]:
            seconds_elapsed = (datetime.datetime.now() - sc.start_time).total_seconds()
            if sc.interval - seconds_elapsed <= time_threshold:
                return True

    def __perform_action(self, action):
        """Perform the given action"""
        desc = action["description"]
        identifiers = action.get("identifiers")

        if "vp" in action:
            self.reconf_module.change_variant(action["vp"], desc, identifiers)
        else:
            self.reconf_module.change_attributes(action["attributes"], desc)

        self.__performed_actions.append(action)
