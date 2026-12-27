import copy

import numpy as np
import pandas as pd
import pytest

from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter

# A Gaussian process fitted to noisy measurements models their noise, on the scale of each objective.

REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
DESCRIPTION = {"Instance": {"GaussianProcessRegressor": {
    "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}}
NOISE_SD = 0.1
MEASUREMENT_BAND = 2 * NOISE_SD  # a measurement falls this close to the objective 95 times in 100
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits
MEASURED_COUNT = 30


def _objectives(*names) -> Objectives:
    return Objectives.from_description({
        name: {"Name": name, "DataType": "float", "Minimization": True, "MinExpectedValue": 0,
               "MaxExpectedValue": float("inf")} for name in names})


def _objective(configurations: pd.DataFrame) -> np.ndarray:
    return (np.sin(3 * configurations["x1"]) + np.cos(4 * configurations["x2"])).to_numpy()


def _second_objective(configurations: pd.DataFrame) -> np.ndarray:
    return ((configurations["x1"] - 0.3) ** 2 + configurations["x2"]).to_numpy()


def _configurations(count: int, rng: np.random.Generator) -> pd.DataFrame:
    return pd.DataFrame({hp.name: rng.uniform(0, 1, count) for hp in REGION})


def _fitted(labels: pd.DataFrame, measured: pd.DataFrame) -> Surrogate:
    surrogate = SurrogateOrchestrator().get_surrogate(DESCRIPTION, REGION, _objectives(*labels.columns))
    assert surrogate.create(measured, labels)
    return surrogate


@pytest.fixture
def measured() -> pd.DataFrame:
    return _configurations(MEASURED_COUNT, np.random.default_rng(0))


@pytest.fixture
def unmeasured() -> pd.DataFrame:
    return _configurations(500, np.random.default_rng(1))


@pytest.fixture
def noise() -> np.ndarray:
    return np.random.default_rng(2).normal(0, NOISE_SD, MEASURED_COUNT)


def test_predictions_at_measured_configurations_are_closer_to_the_objective_than_noisy_measurements(measured, noise):
    measurements = _objective(measured) + noise
    surrogate = _fitted(pd.DataFrame({"Y1": measurements}), measured)

    predicted = surrogate.predict_batch(measured)["Y1"].to_numpy()

    error_of_predictions = np.mean(np.abs(predicted - _objective(measured)))
    error_of_measurements = np.mean(np.abs(measurements - _objective(measured)))
    assert error_of_predictions < (1 - FLOAT_TOLERANCE) * error_of_measurements


def test_predictions_between_measured_configurations_follow_the_objective_despite_noisy_measurements(
        measured, unmeasured, noise):
    surrogate = _fitted(pd.DataFrame({"Y1": _objective(measured) + noise}), measured)

    predicted = surrogate.predict_batch(unmeasured)["Y1"].to_numpy()

    error = np.sqrt(np.mean((predicted - _objective(unmeasured)) ** 2))
    assert error < MEASUREMENT_BAND


def test_measurements_at_another_scale_give_the_predictions_at_that_scale(measured, unmeasured, noise):
    measurements = _objective(measured) + noise
    at_scale_1 = _fitted(pd.DataFrame({"Y1": measurements}), measured).predict_batch(unmeasured)["Y1"]
    at_scale_1000 = _fitted(pd.DataFrame({"Y1": 1000 * measurements}), measured).predict_batch(unmeasured)["Y1"]

    tolerance = FLOAT_TOLERANCE * np.ptp(at_scale_1000)
    assert np.allclose(at_scale_1000.to_numpy(), 1000 * at_scale_1.to_numpy(), rtol=0, atol=tolerance)


def test_a_gaussian_process_of_two_objectives_at_different_scales_predicts_each_on_its_own_scale(
        measured, unmeasured, noise):
    scales = {"Y1": 1, "Y2": 1000}
    labels = pd.DataFrame({"Y1": _objective(measured) + noise,
                           "Y2": scales["Y2"] * (_second_objective(measured) + noise[::-1])})
    surrogate = _fitted(labels, measured)

    predicted = surrogate.predict_batch(unmeasured)

    for name, objective in [("Y1", _objective), ("Y2", _second_objective)]:
        error = np.sqrt(np.mean((predicted[name].to_numpy() - scales[name] * objective(unmeasured)) ** 2))
        assert error < scales[name] * MEASUREMENT_BAND, name


def test_the_products_parameters_reach_the_model():
    description = copy.deepcopy(DESCRIPTION)
    description["Instance"]["GaussianProcessRegressor"]["Parameters"]["n_restarts_optimizer"] = 3

    surrogate = SurrogateOrchestrator().get_surrogate(description, REGION, _objectives("Y1"))

    assert surrogate.surrogate_instance.get_params()["n_restarts_optimizer"] == 3
