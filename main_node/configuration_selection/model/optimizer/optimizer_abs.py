import numpy as np
import pandas as pd
import pygmo as pg
from typing import Dict, Sequence, Tuple, Mapping
from abc import ABC, abstractmethod

from configuration_selection.model.value_transformer.value_transformer_orchestrator import ValueTransformerOrchestrator
from configuration_selection.model.value_transformer.acquisition_function_abs import AcquisitionFunction
from configuration_selection.model.value_transformer.value_scalarizator_abs import ValueScalarizator
from configuration_selection.model.configuration_transformer.configuration_transformer_abs import ConfigurationTransformer
from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model import configuration_transformation
from core_entities.search_space import Hyperparameter
from core_entities.objectives import Criterion, Objectives


class Optimizer(ABC):
    def __init__(self, optimizer_description: Dict, region: Tuple, objectives: Objectives):
        self.region = region
        self.objectives = objectives
        self.feature_name = list(optimizer_description['Instance'].keys())[0]
        self.optimizer_description = optimizer_description

        # Configuration Transformers
        self.mapping_config_transformer_parameter: Mapping[ConfigurationTransformer, Tuple[Hyperparameter]] = (
            configuration_transformation.build_transformers(optimizer_description, region))

        # Value Transformers
        self.value_transformers = []
        self.scalarized = False
        self.value_transformer_orchestrator = ValueTransformerOrchestrator()
        for i in optimizer_description.items():
            if "ValueTransformer" in i[0]:
                for vt in i[1].items():
                    if vt[0] == "ValueScalarizator":
                        self.scalarized = True
                    value_transformer = self.value_transformer_orchestrator.get_value_transformer(vt, objectives)
                    self.value_transformers.append(value_transformer)

    def optimize(self, surrogate: Surrogate) -> pd.DataFrame:
        """
        Passes the measured results of the surrogate to the acquisition functions of the optimizer, then searches.
        :param surrogate: surrogate used for evaluation.
        :return: a list of evaluated configurations, sorted by their quality, the best first.
        """
        for value_transformer in self.value_transformers:
            if isinstance(value_transformer, AcquisitionFunction):
                value_transformer.receive_measured_results(surrogate.measured_results())
        return self._optimize(surrogate)

    @abstractmethod
    def _optimize(self, surrogate: Surrogate) -> pd.DataFrame:
        """
        :param surrogate: surrogate used for evaluation.
        :return: a list of evaluated configurations, sorted by their quality, the best first.
        """
        pass

    def resolve_criteria(self, surrogate: Surrogate) -> Tuple[Criterion, ...]:
        """
        Resolves the name and the direction of every column the candidates are ranked by: what the surrogate declares,
        mapped by the value transformers of the optimizer. A value that is not the prediction of an objective (a ratio, an
        upper confidence bound, a weighted sum) keeps its own name.
        :param surrogate: the surrogate that predicts the candidates.
        :return: one criterion per ranked column, named as the column.
        :raises ValueError: if the surrogate predicts columns without a direction that no value transformer gives one.
        """
        criteria = surrogate.output_criteria()
        for value_transformer in self.value_transformers:
            criteria = value_transformer.transform_criteria(criteria)
        if criteria is None:
            raise ValueError(f"The columns {type(surrogate).__name__} predicts have no direction to rank candidates by: "
                             f"an acquisition function has to turn them into a score.")
        return tuple(criteria)

    def _rank_candidates(self, candidates: pd.DataFrame, criteria: Sequence[Criterion]) -> pd.DataFrame:
        """
        Sorts candidates by their predicted quality, the best first, each column in its own direction.
        :param candidates: parameter values of candidates, followed by their predictions.
        :param criteria: the columns that hold the predictions to rank, with their directions.
        :return: the same candidates, reordered, with a default index.
        """
        if candidates.empty:
            return candidates
        label_columns = [criterion.name for criterion in criteria]
        values_to_minimize = candidates[label_columns].to_numpy(dtype=float) * np.array([c.sign for c in criteria])
        if len(label_columns) == 1:
            order = np.argsort(values_to_minimize[:, 0], kind="stable")
        else:
            order = pg.sort_population_mo(values_to_minimize.tolist())
        return candidates.iloc[order].reset_index(drop=True)

    def _transform_configuration(self, features: pd.DataFrame) -> pd.DataFrame:
        return configuration_transformation.transform(features, self.mapping_config_transformer_parameter)

    def _inverse_transform_configuration(self, optimized_features: pd.DataFrame) -> pd.DataFrame:
        return configuration_transformation.inverse_transform(optimized_features, self.mapping_config_transformer_parameter)

    def _transform_values(self, predicted: pd.DataFrame, surrogate: Surrogate) -> pd.DataFrame:
        """
        :param predicted: what the surrogate predicts, one row per configuration.
        :param surrogate: the surrogate that predicted it.
        :return: the prediction after the value transformers of the optimizer. A scalarizer gets the columns of the
        criteria the surrogate declares (of a probabilistic surrogate the means, not their standard deviations), an
        acquisition function every column.
        """
        transformed = predicted
        for vt in self.value_transformers:
            if isinstance(vt, ValueScalarizator):
                transformed = transformed[[criterion.name for criterion in surrogate.output_criteria()]]
            transformed = vt.transform(transformed)
        return transformed
