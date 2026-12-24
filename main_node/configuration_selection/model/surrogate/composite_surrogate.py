import pandas as pd
from typing import Optional, Tuple

from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from core_entities.objectives import Criterion, Objectives


class CompositeSurrogate(Surrogate):
    def __init__(self, surrogates: Tuple[Surrogate], region: Tuple):
        self.surrogates = surrogates
        surrogate_description = {}
        for s in surrogates:
            key = f"{s.feature_name}_{'_'.join(s.objectives.names)}"
            surrogate_description[key] = s.surrogate_description
        # the union of the surrogates' objectives, each name once
        objectives = Objectives(tuple({o.name: o for s in surrogates for o in s.objectives}.values()))

        super().__init__(surrogate_description, region, objectives)
        self.multi_objective = True

    def output_criteria(self) -> Optional[Tuple[Criterion, ...]]:
        declarations = [s.output_criteria() for s in self.surrogates]
        if any(declaration is None for declaration in declarations):
            return None
        return tuple(criterion for declaration in declarations for criterion in declaration)

    def _create(self, features: pd.DataFrame, labels: pd.DataFrame) -> bool:
        is_built = []
        for s in self.surrogates:
            i_b = s.create(features, labels[s.objectives.names])
            is_built.append(i_b)
        return all(is_built) is True

    def _predict(self, cfg: pd.Series, transform: bool = True) -> pd.DataFrame:
        result = pd.DataFrame()

        for s in self.surrogates:
            if result.empty:
                result = s.predict(cfg, transform)
            else:
                temp = s.predict(cfg, transform)
                result = result.join(temp)
        return result

    def _predict_batch(self, configurations: pd.DataFrame, transform: bool = True) -> pd.DataFrame:
        result = pd.DataFrame()

        for s in self.surrogates:
            if result.empty:
                result = s.predict_batch(configurations, transform)
            else:
                temp = s.predict_batch(configurations, transform)
                result = result.join(temp)
        return result
