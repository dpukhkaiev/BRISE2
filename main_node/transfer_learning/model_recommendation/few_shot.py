import pickle
from typing import Dict, List, Optional

from transfer_learning.model_recommendation.model_recommendation_abs import ModelRecommendation
from configuration_selection.model.model import Model
from core_entities.search_space import Hyperparameter


class FewShotRecommendation(ModelRecommendation):
    def __init__(self, experiment_description: Dict, experiment_id):
        super().__init__(experiment_description, experiment_id)
        self.was_model_transferred = False
        self.is_few_shot = True

    def recommend_best_model(self, similar_experiments: List) -> Optional[Dict]:
        """
        Take the models of the last combination that the first similar experiment with dumped models made (one model per
        level of its search space), once.
        :return: the descriptions of the models to be used by the predictor, {model name: {"Surrogate": ..., "Optimizer": ...}},
        or None if the models were transferred before or no similar experiment dumped its models
        """
        if self.was_model_transferred:
            return None
        source = None
        for experiment in similar_experiments:
            if self.were_models_dumped(experiment["Models_dumps"]):
                source = experiment
                break
        if source is None:
            return None
        self.was_model_transferred = True
        last_dump = source["Models_dumps"][-1]
        models: List[Model] = [pickle.loads(model) for model in last_dump]
        return {model.model_name: self._surrogate_and_optimizer(
            model.created_surrogates_descriptions_and_objectives_and_optimizer_descriptions) for model in models}

    @staticmethod
    def were_models_dumped(model_dumps: list):
        if len(model_dumps) == 0:
            return False
        were_models_dumped = True
        for model_dump in model_dumps:
            if model_dump is None:
                were_models_dumped = False
        return were_models_dumped
