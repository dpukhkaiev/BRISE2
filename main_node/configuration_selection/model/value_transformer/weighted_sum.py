import pandas as pd
from typing import Dict, Optional, Tuple

from configuration_selection.model.value_transformer.value_scalarizator_abs import ValueScalarizator
from core_entities.objectives import Criterion, Objectives


class WeightedSum(ValueScalarizator):
    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)
        self.weights = value_transformer_description[self.feature_name]["Weights"]

    def transform_criteria(self, criteria: Optional[Tuple[Criterion, ...]]) -> Tuple[Criterion, ...]:
        # named after the incoming criteria, or after the objectives if None comes in; the criteria are checked when
        # values are transformed
        inputs = self.objectives if criteria is None else criteria
        return (Criterion.derived("weighted_sum", inputs, minimization=True),)

    def _transform(self, objective_function_values: pd.DataFrame,
                   criteria: Optional[Tuple[Criterion, ...]]) -> pd.DataFrame:
        if criteria is None:
            raise ValueError(f"{type(self).__name__} sums each column in its criterion's direction, and the columns came "
                             f"without criteria.")
        assert len(criteria) == len(self.weights)
        # a maximized criterion is weighted by its negation, so that the sum is to be minimized
        signed_weights = [weight * criterion.sign for weight, criterion in zip(self.weights, criteria)]
        values = objective_function_values[[criterion.name for criterion in criteria]]
        return values.dot(signed_weights).to_frame(self.transform_criteria(criteria)[0].name)
