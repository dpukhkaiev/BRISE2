import datetime
import os
from stop_condition.stop_condition import StopCondition


class ValidationBasedType(StopCondition):

    def __init__(self, stop_condition_parameters: dict, description: dict, experiment_id: str, start_time: datetime.datetime, generation: int):
        super().__init__(stop_condition_parameters, description, experiment_id, start_time, generation)
        if os.environ.get('TEST_MODE') != 'UNIT_TEST':
            self.start_threads()

    def is_finish(self):
        last_model_is_valid = \
            self.database.get_last_record_by_experiment_id("Experiment_state", self.experiment_id)["is_model_valid"]
        if last_model_is_valid:
            self.decision = True
        self.logger.debug(f"Last model was{'' if last_model_is_valid else ' not'} valid.")
