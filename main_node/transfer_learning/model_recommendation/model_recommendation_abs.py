import os
import logging
from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from core_entities.search_space import Hyperparameter
from configuration_selection.model.model import Model
from tools.mongo_dao import MongoDB


class ModelRecommendation(ABC):

    def __init__(self, experiment_description: Dict, experiment_id):
        self.experiment_description = experiment_description
        self.experiment_id = experiment_id
        self.feature_name = list(self.experiment_description["TransferLearning"]["ModelRecommendation"].keys())[0]
        self.is_few_shot = False
        self.logger = logging.getLogger(__name__)
        self.database = MongoDB(os.getenv("BRISE_DATABASE_HOST"),
                                os.getenv("BRISE_DATABASE_PORT"),
                                os.getenv("BRISE_DATABASE_NAME"),
                                os.getenv("BRISE_DATABASE_USER"),
                                os.getenv("BRISE_DATABASE_PASS"))

    @abstractmethod
    def recommend_best_model(self, similar_experiments: List) -> Optional[Dict]:
        """
       Get the most relevant model from the most similar experiment (if it is possible)
       to use it within the target experiment.
       :return: the descriptions of the models to be used by the predictor, {model name: {"Surrogate": ..., "Optimizer": ...}},
       or None if there is no recommendation
       """
        pass

    @staticmethod
    def _surrogate_and_optimizer(record: List[Dict]) -> Dict:
        """
        Read the recommendation of a model from the record that the model made of its last prediction.
        :param record: the descriptions of the surrogates that the model built in that prediction, each with its optimizer
        :return: {"Surrogate": ..., "Optimizer": ...}
        """
        return {"Surrogate": record[0]["Surrogate"], "Optimizer": record[0]["Optimizer"]}
