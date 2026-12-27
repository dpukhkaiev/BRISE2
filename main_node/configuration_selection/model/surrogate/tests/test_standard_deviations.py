import numpy as np
import pandas as pd
import pytest

from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter

# A probabilistic surrogate predicts, next to each criterion's mean, its standard deviation as a column of its own,
# named in function notation.

REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
GAUSSIAN_PROCESS = {"GaussianProcessRegressor": {
    "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}
BAYESIAN_RIDGE = {"BayesianRidgeRegression": {
    "MultiObjective": False, "Type": "sklearn_bayesian_ridge", "Class": "sklearn.linear_model.BayesianRidge"}}
LINEAR_REGRESSION = {"LinearRegression": {
    "MultiObjective": False, "Type": "sklearn_model_wrapper", "Class": "sklearn.linear_model.LinearRegression"}}
# the objectives' spreads differ, and so do the standard deviations of a GP of both: a swapped column shows
PROBABILISTIC_CASES = {
    "gaussian_process_of_one_objective": (GAUSSIAN_PROCESS, ("Y1",)),
    "gaussian_process_of_two_objectives": (GAUSSIAN_PROCESS, ("Y1", "Y2")),
    "bayesian_ridge": (BAYESIAN_RIDGE, ("Y1",)),
}
MEASURED_COUNT = 30
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits


def _objectives(*names) -> Objectives:
    return Objectives.from_description({
        name: {"Name": name, "DataType": "float", "Minimization": True, "MinExpectedValue": 0,
               "MaxExpectedValue": float("inf")} for name in names})


def _configurations(count: int, rng: np.random.Generator) -> pd.DataFrame:
    return pd.DataFrame({hp.name: rng.uniform(0, 1, count) for hp in REGION})


def _labels(configurations: pd.DataFrame, names) -> pd.DataFrame:
    functions = {"Y1": np.sin(3 * configurations["x1"]) + np.cos(4 * configurations["x2"]),
                 "Y2": (configurations["x1"] - 0.3) ** 2 + configurations["x2"]}
    return pd.DataFrame({name: functions[name] for name in names})


def _fitted(instance, names) -> Surrogate:
    surrogate = SurrogateOrchestrator().get_surrogate({"Instance": instance}, REGION, _objectives(*names))
    measured = _configurations(MEASURED_COUNT, np.random.default_rng(0))
    assert surrogate.create(measured, _labels(measured, names))
    return surrogate


@pytest.fixture
def unmeasured() -> pd.DataFrame:
    return _configurations(50, np.random.default_rng(1))


@pytest.mark.parametrize("instance, names", PROBABILISTIC_CASES.values(), ids=PROBABILISTIC_CASES.keys())
def test_a_probabilistic_surrogate_predicts_the_mean_and_the_standard_deviation_its_model_gives_for_each_criterion(
        instance, names, unmeasured):
    surrogate = _fitted(instance, names)

    predicted = surrogate.predict_batch(unmeasured)

    # the reference is the surrogate instance, asked for its standard deviations; without configuration transformers it
    # gets the configurations as they are, and its results are taken as arrays, a column per criterion
    means, deviations = surrogate.surrogate_instance.predict(unmeasured, return_std=True)
    means, deviations = np.asarray(means).reshape(len(unmeasured), -1), np.asarray(deviations).reshape(len(unmeasured), -1)
    assert set(predicted.columns) == set(names) | {f"std({name})" for name in names}
    for position, name in enumerate(names):
        np.testing.assert_allclose(predicted[name].to_numpy(), means[:, position], rtol=FLOAT_TOLERANCE)
        np.testing.assert_allclose(predicted[f"std({name})"].to_numpy(), deviations[:, position], rtol=FLOAT_TOLERANCE)


def test_a_surrogate_of_a_model_without_standard_deviations_predicts_its_criteria_only(unmeasured):
    surrogate = _fitted(LINEAR_REGRESSION, ("Y1",))

    predicted = surrogate.predict_batch(unmeasured)

    assert list(predicted.columns) == [criterion.name for criterion in surrogate.output_criteria()]

