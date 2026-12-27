import pandas as pd
from typing import Dict, Optional, Sequence, Tuple

from configuration_selection.model.value_transformer.value_scalarizator_abs import ValueScalarizator
from core_entities.objectives import Criterion, Objectives


class WeightedSum(ValueScalarizator):
    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)
        self.weights = value_transformer_description[self.feature_name]["Weights"]
        # a maximized objective is weighted by its negation, so that the sum is to be minimized
        self.signed_weights = [weight * objective.sign for weight, objective in zip(self.weights, objectives)]

    def transform_criteria(self, criteria: Optional[Sequence[Criterion]]) -> Tuple[Criterion, ...]:
        # named after the incoming criteria, or after the objectives if None comes in; the criteria are checked when
        # values are transformed
        inputs = self.objectives if criteria is None else criteria
        return (Criterion.derived("weighted_sum", inputs, minimization=True),)

    def _transform(self, objective_function_values: pd.DataFrame) -> pd.DataFrame:
        assert len(objective_function_values.columns) == len(self.weights) == len(self.signed_weights)
        transformed_objective_function_values = objective_function_values.dot(self.signed_weights)
        weighted_sum = Criterion.derived("weighted_sum", self.objectives, minimization=True)
        return transformed_objective_function_values.to_frame(weighted_sum.name)
