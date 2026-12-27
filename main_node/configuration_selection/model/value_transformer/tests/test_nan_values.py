import numpy as np
import pandas as pd
import pytest

from configuration_selection.model.value_transformer.expected_hypervolume_improvement import (
    ExpectedHypervolumeImprovement)
from configuration_selection.model.value_transformer.normalized_weighted_sum import NormalizedWeightedSum
from configuration_selection.model.value_transformer.tpe_ei import TpeEi
from configuration_selection.model.value_transformer.weighted_sum import WeightedSum
from core_entities.objectives import Objectives

# A value transformer whose output holds NaN fails with an error that names it, through each kind of value transformer (a
# scalarization, an acquisition function). Plus and minus infinity pass.


def _objectives(*names) -> Objectives:
    return Objectives.from_description({name: {"Name": name, "DataType": "float", "Minimization": True,
                                               "MinExpectedValue": 0, "MaxExpectedValue": 10} for name in names})


OBJECTIVES = _objectives("Y1", "Y2")


def _weighted_sum() -> WeightedSum:
    return WeightedSum({"WeightedSum": {"Type": "weighted_sum", "Weights": [1, 1]}}, OBJECTIVES)


def _normalized_weighted_sum() -> NormalizedWeightedSum:
    return NormalizedWeightedSum({"NormalizedWeightedSum": {"Type": "normalized_weighted_sum", "Weights": [1, 1]}},
                                 OBJECTIVES)


def _tpe_ei() -> TpeEi:
    return TpeEi({"TPE_EI": {"Type": "tpe_ei"}}, _objectives("Y1"))


def _expected_hypervolume_improvement() -> ExpectedHypervolumeImprovement:
    function = ExpectedHypervolumeImprovement(
        {"ExpectedHypervolumeImprovement": {"Type": "expected_hypervolume_improvement"}}, OBJECTIVES)
    function.prepare(tuple(OBJECTIVES), pd.DataFrame({"Y1": [0.0, 1.0], "Y2": [1.0, 0.0]}))
    return function


# every value transformer, with an input whose output is NaN and the criteria of its columns (a TPE's densities have
# none): a scalarization gets plus and minus infinity, which sum to NaN; an acquisition function gets a NaN that no
# surrogate gives, since the test is for the check, not for the surrogate
NAN_CASES = [
    pytest.param(_weighted_sum, pd.DataFrame({"Y1": [np.inf], "Y2": [-np.inf]}), tuple(OBJECTIVES),
                 "WeightedSum", id="weighted sum"),
    pytest.param(_normalized_weighted_sum, pd.DataFrame({"Y1": [np.inf], "Y2": [-np.inf]}),
                 tuple(OBJECTIVES), "NormalizedWeightedSum", id="normalized weighted sum"),
    pytest.param(_tpe_ei, pd.DataFrame({"Y1_probability_good": [np.nan], "Y1_probability_bad": [0.5]}), None, "TpeEi",
                 id="tpe ei"),
    pytest.param(_expected_hypervolume_improvement,
                 pd.DataFrame({"Y1": [np.nan], "Y2": [0.5], "std(Y1)": [0.1], "std(Y2)": [0.1]}),
                 tuple(OBJECTIVES), "ExpectedHypervolumeImprovement",
                 id="expected hypervolume improvement"),
]
SCALARIZATIONS = [pytest.param(_weighted_sum, id="weighted sum"),
                  pytest.param(_normalized_weighted_sum, id="normalized weighted sum")]


@pytest.mark.parametrize("make_transformer, values, criteria, name", NAN_CASES)
def test_a_value_transformer_that_gives_nan_fails_with_an_error_naming_it(make_transformer, values, criteria, name):
    with pytest.raises(ValueError, match=rf"\b{name}\b"):
        make_transformer().transform(values, criteria)


@pytest.mark.parametrize("make_transformer", SCALARIZATIONS)
@pytest.mark.parametrize("infinity", [np.inf, -np.inf])
def test_a_scalarization_with_one_infinite_objective_is_infinite(make_transformer, infinity):
    transformed = make_transformer().transform(pd.DataFrame({"Y1": [infinity], "Y2": [1.0]}), tuple(OBJECTIVES))

    assert transformed.iloc[0, 0] == infinity
