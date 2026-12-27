import pandas as pd
from typing import Dict, Optional, Tuple

from configuration_selection.model.value_transformer.value_scalarizator_abs import ValueScalarizator
from core_entities.objectives import Criterion, Objectives


class NormalizedWeightedSum(ValueScalarizator):
    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)
        self.weights = value_transformer_description[self.feature_name]["Weights"]

    def transform_criteria(self, criteria: Optional[Tuple[Criterion, ...]]) -> Tuple[Criterion, ...]:
        # named after the incoming criteria, or after the objectives if None comes in; the criteria are checked when
        # values are transformed
        inputs = self.objectives if criteria is None else criteria
        return (Criterion.derived("normalized_weighted_sum", inputs, minimization=True),)

    def _transform(self, objective_function_values: pd.DataFrame,
                   criteria: Optional[Tuple[Criterion, ...]]) -> pd.DataFrame:
        if criteria is None:
            raise ValueError(f"{type(self).__name__} sums each column in its criterion's direction, and the columns came "
                             f"without criteria.")
        assert len(criteria) == len(self.weights)
        # every column on one scale by the expected range of the objective at its position: 0 is the best value it is
        # expected to take in its criterion's direction, 1 the worst; a value outside the range lands outside [0, 1],
        # it is not clipped
        normalized = pd.DataFrame(index=objective_function_values.index)
        for criterion, objective in zip(criteria, self.objectives):
            lowest, highest = objective.expected_range
            best, worst = (lowest, highest) if criterion.minimization else (highest, lowest)
            normalized[criterion.name] = (objective_function_values[criterion.name] - best) / (worst - best)
        return normalized.dot(self.weights).to_frame(self.transform_criteria(criteria)[0].name)
