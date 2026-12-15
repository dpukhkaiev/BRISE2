import datetime
import os
import pickle

from stop_condition.stop_condition import StopCondition


class GuaranteedType(StopCondition):

    def __init__(self, stop_condition_parameters: dict, description: dict, experiment_id: str, start_time: datetime.datetime, generation: int):
        super().__init__(stop_condition_parameters, description, experiment_id, start_time, generation)
        if os.environ.get('TEST_MODE') != 'UNIT_TEST':
            self.start_threads()

    def is_finish(self):
        current_best_configuration = \
            self.database.get_last_record_by_experiment_id("Experiment_state", self.experiment_id)["Current_solution"]
        default_configuration = \
            self.database.get_last_record_by_experiment_id("Search_space", self.experiment_id)["Default_configuration"]
        current_best_configuration = pickle.loads(current_best_configuration["ConfigurationObject"])
        default_configuration = pickle.loads(default_configuration["ConfigurationObject"])

        if current_best_configuration != default_configuration:
            self.decision = True
        self.logger.debug(f"Default Configuration - {default_configuration}. "
                          f"Current best Configuration - {current_best_configuration}.")
