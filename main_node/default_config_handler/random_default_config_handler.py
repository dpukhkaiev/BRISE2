from default_config_handler.default_configuration_handler_abs import DefaultConfigurationHandler
from core_entities.experiment import Experiment
from configuration_selection.model.predictor import Predictor
from core_entities.configuration import Configuration
from reconfiguration.effector import EffectorRegistry


class RandomDefaultConfigurationHandler(DefaultConfigurationHandler):
    def __init__(self, default_configuration_handler_description: dict, experiment: Experiment):
        super().__init__(default_configuration_handler_description, experiment)
        # The predictor has a registry of its own: it is not reconfigured
        self.predictor = Predictor(experiment.unique_id, experiment.description, experiment.search_space, EffectorRegistry())

    def _build_default_configuration(self) -> Configuration:
        configuration = self.predictor.predict([], True)[0]
        configuration.type = Configuration.Type.DEFAULT

        return configuration
