import pandas as pd
from typing import Dict, Optional, Tuple, Mapping
from abc import ABC, abstractmethod

from configuration_selection.model.value_transformer.value_transformer_orchestrator import ValueTransformerOrchestrator
from configuration_selection.model.configuration_transformer.configuration_transformer_abs import ConfigurationTransformer
from configuration_selection.model import configuration_transformation
from core_entities.search_space import Hyperparameter, find_parameters_activated_within_region
from core_entities.objectives import Criterion, Objectives


class Surrogate(ABC):
    def __init__(self, surrogate_description: Dict, region: Tuple, objectives: Objectives):
        self.surrogate_instance = None
        self.region = region
        self.objectives = objectives
        self.surrogate_description = surrogate_description

        self.feature_name = ""
        if "Instance" in surrogate_description.keys():  # Composite surrogates don't have an Instance as a top level feature
            keys = list(surrogate_description['Instance'].keys())
            assert len(keys) == 1
            self.feature_name = keys[0]

        # Configuration Transformers
        self.parameters_activated_within_region = find_parameters_activated_within_region(region)
        self.mapping_config_transformer_parameter: Mapping[ConfigurationTransformer, Tuple[Hyperparameter]] = (
            configuration_transformation.build_transformers(
                surrogate_description, region, frozenset(hp.name for hp in self.parameters_activated_within_region)))

        # Value Transformers
        self.value_transformers = []
        self.value_transformer_orchestrator = ValueTransformerOrchestrator()
        self.scalarized = False
        for i in surrogate_description.items():
            if "ValueTransformer" in i[0]:
                for vt in i[1].items():
                    if vt[0] == "ValueScalarizator":
                        self.scalarized = True
                    value_transformer = self.value_transformer_orchestrator.get_value_transformer(vt, objectives)
                    self.value_transformers.append(value_transformer)

        self.multi_objective = False
        self._measured_results = pd.DataFrame(columns=[criterion.name for criterion in self._label_criteria()])

    def create(self, features: pd.DataFrame, labels: pd.DataFrame) -> bool:
        """
        Builds the surrogate on measured configurations and, if it is built, keeps their results after its value
        transformers (`measured_results`).
        :param features: the measured configurations, one per row.
        :param labels: their measured results, a column per objective.
        :return: whether the surrogate is built.
        """
        is_built = self._create(features, labels)
        if is_built:
            # the base's chain of value transformers: a DataFrame, whatever a surrogate makes of the labels for its fit
            self._measured_results = Surrogate._transform_values(self, labels).reset_index(drop=True)
        return is_built

    @abstractmethod
    def _create(self, features: pd.DataFrame, labels: pd.DataFrame) -> bool:
        """
        Builds the surrogate on measured configurations.
        :param features: the measured configurations, one per row.
        :param labels: their measured results, a column per objective.
        :return: whether the surrogate is built.
        """
        pass

    def measured_results(self) -> pd.DataFrame:
        """
        :return: the measured results of the configurations the surrogate was last built on, after its value
        transformers, a column per criterion it was built on (the objectives, or what its value transformers make of
        them); no rows before it is built.
        """
        return self._measured_results

    def predict(self, configuration: pd.Series, transform: bool = True) -> pd.DataFrame:
        """
        Predict exactly one configuration to be used by the optimizer and validator
        :param configuration: configuration to be predicted
        :param transform: whether to apply the transformation or not, e.g., if transformation is already done by the optimizer
        :return: predicted value(-s) as a Dataframe
        :raises ValueError: if a predicted value is NaN.
        """
        predicted = self._predict(configuration, transform)
        self._reject_nan(predicted)
        return predicted

    def predict_batch(self, configurations: pd.DataFrame, transform: bool = True) -> pd.DataFrame:
        """
        Predict several configurations at once, instead of one at a time via predict(). Intended for optimizers
        that evaluate many candidates per optimize() call (e.g. random search), where batching the predictions
        can be significantly cheaper than calling predict() once per candidate.
        :param configurations: configurations to be predicted, one per row
        :param transform: whether to apply the transformation or not, e.g., if transformation is already done by the optimizer
        :return: predicted value(-s) as a Dataframe, one row per input configuration, in the same row order,
        with a default RangeIndex (0..n-1)
        :raises ValueError: if a predicted value is NaN.
        """
        predicted = self._predict_batch(configurations, transform)
        self._reject_nan(predicted)
        return predicted

    @abstractmethod
    def _predict(self, configuration: pd.Series, transform: bool = True) -> pd.DataFrame:
        """
        Predict exactly one configuration to be used by the optimizer and validator
        :param configuration: configuration to be predicted
        :param transform: whether to apply the transformation or not, e.g., if transformation is already done by the optimizer
        :return: predicted value(-s) as a Dataframe
        """
        pass

    @abstractmethod
    def _predict_batch(self, configurations: pd.DataFrame, transform: bool = True) -> pd.DataFrame:
        """
        Predict several configurations at once, instead of one at a time via predict(). Intended for optimizers
        that evaluate many candidates per optimize() call (e.g. random search), where batching the predictions
        can be significantly cheaper than calling predict() once per candidate.
        :param configurations: configurations to be predicted, one per row
        :param transform: whether to apply the transformation or not, e.g., if transformation is already done by the optimizer
        :return: predicted value(-s) as a Dataframe, one row per input configuration, in the same row order,
        with a default RangeIndex (0..n-1)
        """
        pass

    def _reject_nan(self, predicted: pd.DataFrame) -> None:
        """
        A NaN has no rank: an optimizer that gets one carries on without an error. Plus and minus infinity are values.
        :raises ValueError: if a predicted value is NaN.
        """
        has_nan = predicted.isna()
        if has_nan.to_numpy().any():
            columns = predicted.columns[has_nan.any()].tolist()
            raise ValueError(f"{type(self).__name__} predicted NaN in the columns {columns}, "
                             f"in {int(has_nan.any(axis=1).sum())} of {len(predicted)} predicted rows.")

    def _label_criteria(self) -> Tuple[Criterion, ...]:
        """
        :return: the declarations of the labels after the value transformers of the surrogate.
        """
        criteria = tuple(self.objectives)
        for value_transformer in self.value_transformers:
            criteria = value_transformer.transform_criteria(criteria)
        return criteria

    def output_criteria(self) -> Optional[Tuple[Criterion, ...]]:
        """
        :return: the declaration of each column `predict` returns, with the direction candidates are ranked in; None if
        the columns have no rankable direction.
        """
        return self._label_criteria()

    def _transform_configuration(self, features: pd.DataFrame) -> pd.DataFrame:
        return configuration_transformation.transform(
            features, self.mapping_config_transformer_parameter, self.parameters_activated_within_region)

    def _transform_values_to_maximize(self, labels: pd.DataFrame) -> pd.DataFrame:
        """
        :return: the transformed labels, each column oriented so that a higher value is better, by its declared direction.
        """
        orientation = [-criterion.sign for criterion in self._label_criteria()]
        return self._transform_values(labels) * orientation

    def _transform_values(self, labels: pd.DataFrame) -> pd.DataFrame:
        transformed_labels = pd.DataFrame()
        if len(self.value_transformers) > 0:
            for vt in self.value_transformers:
                if transformed_labels.empty:
                    transformed_labels = vt.transform(labels)
                else:
                    transformed_labels = vt.transform(transformed_labels)
        else:
            transformed_labels = labels
        return transformed_labels
