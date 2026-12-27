import numpy as np
import pandas as pd

from configuration_selection.model.surrogate.sklearn_wrapper import SklearnWrapper
from core_entities.objectives import Criterion


class SklearnProbabilisticWrapper(SklearnWrapper):
    """
    A sklearn surrogate instance that predicts a standard deviation with each mean: the prediction holds, next to each
    criterion, the standard deviation the surrogate instance gives for it, in a column std(criterion). The criteria it
    declares are the means.
    """

    def _instance_predict(self, configurations: pd.DataFrame) -> pd.DataFrame:
        # the instance gets the configurations as floats, and its means and standard deviations are taken as arrays
        means, deviations = self.surrogate_instance.predict(configurations.astype(float), return_std=True)
        criteria = self.output_criteria()
        predicted = pd.DataFrame(np.asarray(means), columns=[criterion.name for criterion in criteria])
        # a standard deviation is not ranked: only the name of the derived criterion is used
        names = [Criterion.derived("std", [criterion], minimization=True).name for criterion in criteria]
        return predicted.join(pd.DataFrame(np.asarray(deviations), columns=names))
