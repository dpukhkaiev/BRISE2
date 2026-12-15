import datetime
import os
from stop_condition.stop_condition import StopCondition


class BadConfigurationBasedType(StopCondition):

    def __init__(self, stop_condition_parameters: dict, description: dict, experiment_id: str, start_time: datetime.datetime, generation: int):
        super().__init__(stop_condition_parameters, description, experiment_id, start_time, generation)
        self.threshold = stop_condition_parameters["Parameters"]["MaxBadConfigurations"]
        if os.environ.get('TEST_MODE') != 'UNIT_TEST':
            self.start_threads()

    def is_finish(self):
        bad_configurations_number = \
            self.database.get_last_record_by_experiment_id("Experiment_state", self.experiment_id)["Number_of_bad_configs"]
        if bad_configurations_number >= self.threshold:
            self.decision = True
        self.logger.debug(f"Currently {bad_configurations_number} bad Configurations in Experiment.")
