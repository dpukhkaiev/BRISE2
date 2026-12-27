import numpy as np
import pandas as pd
import pytest

from configuration_selection.model.surrogate.composite_surrogate import CompositeSurrogate
from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter

# A prediction that is NaN has no rank, and an optimizer that gets one carries on without an error. A surrogate that
# predicts NaN fails with an error that names it, whoever asks, through either entry point.

X = FloatHyperparameter("x", 0, 0.0, 1.0)
ENTRY_POINTS = ["predict", "predict_batch"]


def _objectives(*names) -> Objectives:
    return Objectives.from_description({name: {"Name": name, "DataType": "float", "Minimization": True,
                                               "MinExpectedValue": 0, "MaxExpectedValue": float("inf")} for name in names})


class FixedPrediction(Surrogate):
    """Predicts the frame it is given: `predict` its first row, `predict_batch` all of it."""

    def __init__(self, prediction: pd.DataFrame):
        super().__init__({}, (X,), _objectives(*prediction.columns))
        self.prediction = prediction

    def _create(self, features, labels) -> bool:
        return True

    def _predict(self, cfg: pd.Series, transform: bool = True) -> pd.DataFrame:
        return self.prediction.iloc[[0]].reset_index(drop=True)

    def _predict_batch(self, configurations: pd.DataFrame, transform: bool = True) -> pd.DataFrame:
        return self.prediction.copy()


class FiniteSurrogate(FixedPrediction):
    pass


class BrokenSurrogate(FixedPrediction):
    pass


def _predicted(surrogate: Surrogate, entry_point: str) -> pd.DataFrame:
    if entry_point == "predict":
        return surrogate.predict(pd.Series({"x": 0.5}))
    return surrogate.predict_batch(pd.DataFrame({"x": [0.1, 0.9]}))


@pytest.mark.parametrize("entry_point", ENTRY_POINTS)
def test_a_surrogate_that_predicts_nan_fails_with_an_error_naming_it_and_the_column(entry_point):
    surrogate = FixedPrediction(pd.DataFrame({"Y1": [np.nan, 2.0]}))

    with pytest.raises(ValueError) as error:
        _predicted(surrogate, entry_point)

    assert "FixedPrediction" in str(error.value) and "Y1" in str(error.value)


@pytest.mark.parametrize("entry_point", ENTRY_POINTS)
def test_a_composite_surrogate_fails_with_an_error_naming_the_part_that_predicts_nan(entry_point):
    finite = FiniteSurrogate(pd.DataFrame({"Y1": [1.0, 2.0]}))
    broken = BrokenSurrogate(pd.DataFrame({"Y2": [np.nan, 2.0]}))
    composite = CompositeSurrogate((finite, broken), (X,))

    with pytest.raises(ValueError) as error:
        _predicted(composite, entry_point)

    assert "BrokenSurrogate" in str(error.value) and "Y2" in str(error.value)
