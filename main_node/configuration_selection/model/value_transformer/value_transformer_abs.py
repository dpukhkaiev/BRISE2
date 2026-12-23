import pandas as pd
from abc import ABC, abstractmethod
from typing import Dict, Optional, Sequence, Tuple
from core_entities.objectives import Criterion, Objectives


class ValueTransformer(ABC):
    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        self.value_transformer_description = value_transformer_description
        self.feature_name = list(value_transformer_description.keys())[0]
        self.objectives = objectives

    def transform(self, objective_function_values: pd.DataFrame) -> pd.DataFrame:
        """
        :param objective_function_values: the values to transform, one row per configuration.
        :return: the transformed values.
        :raises ValueError: if a transformed value is NaN: a NaN has no rank, and an optimizer that gets one carries on
        without an error. Plus and minus infinity are values.
        """
        transformed = self._transform(objective_function_values)
        has_nan = transformed.isna()
        if has_nan.to_numpy().any():
            columns = transformed.columns[has_nan.any()].tolist()
            raise ValueError(f"{type(self).__name__} gave NaN in the columns {columns}, "
                             f"in {int(has_nan.any(axis=1).sum())} of {len(transformed)} rows.")
        return transformed

    @abstractmethod
    def _transform(self, objective_function_values: pd.DataFrame) -> pd.DataFrame:
        """
        :param objective_function_values: the values to transform, one row per configuration.
        :return: the transformed values.
        """
        pass

    @abstractmethod
    def transform_criteria(self, criteria: Optional[Sequence[Criterion]]) -> Tuple[Criterion, ...]:
        """
        Declares the columns `transform` produces and the direction each is ranked in. It describes the output and
        never checks the input, so that it doesn't depend on how many columns arrive.
        :param criteria: the declarations of the incoming columns, None if they have no rankable direction.
        :return: the declarations of the transformed columns.
        """
        pass
