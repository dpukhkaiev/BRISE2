import numpy as np
import pandas as pd

from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter

# A surrogate keeps the results of the configurations it was last built on, in the space it predicts in: after its own
# value transformers.

REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
OBJECTIVES = Objectives.from_description({
    name: {"Name": name, "DataType": "float", "Minimization": True, "MinExpectedValue": 0,
           "MaxExpectedValue": float("inf")} for name in ("Y1", "Y2")})
GAUSSIAN_PROCESS = {"Instance": {"GaussianProcessRegressor": {
    "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}}
SCALARIZED_LINEAR_REGRESSION = {
    "Instance": {"LinearRegression": {
        "MultiObjective": False, "Type": "sklearn_model_wrapper", "Class": "sklearn.linear_model.LinearRegression"}},
    "ValueTransformers": {"ValueScalarizator": {"WeightedSum": {"Weights": [2, 1], "Type": "weighted_sum"}}},
}


def _measured(count: int, rng: np.random.Generator):
    configurations = pd.DataFrame({hp.name: rng.uniform(0, 1, count) for hp in REGION})
    labels = pd.DataFrame({"Y1": np.sin(3 * configurations["x1"]) + np.cos(4 * configurations["x2"]),
                           "Y2": (configurations["x1"] - 0.3) ** 2 + configurations["x2"]})
    return configurations, labels


def _surrogate(description) -> Surrogate:
    return SurrogateOrchestrator().get_surrogate(description, REGION, OBJECTIVES)


def _assert_results(kept: pd.DataFrame, expected: pd.DataFrame):
    assert list(kept.columns) == list(expected.columns)
    np.testing.assert_array_equal(kept.to_numpy(), expected.to_numpy())


def test_a_scalarizing_surrogate_keeps_the_scalarized_results_it_was_built_on():
    configurations, labels = _measured(30, np.random.default_rng(0))
    surrogate = _surrogate(SCALARIZED_LINEAR_REGRESSION)

    assert surrogate.create(configurations, labels)

    # the weighted sum as the surrogate's own value transformer computes it, named weighted_sum(Y1,Y2)
    _assert_results(surrogate.measured_results(),
                    surrogate.value_transformers[0].transform(labels, tuple(surrogate.objectives)))


def test_a_surrogate_keeps_the_results_of_its_last_build():
    first_configurations, first_labels = _measured(30, np.random.default_rng(0))
    last_configurations, last_labels = _measured(20, np.random.default_rng(1))
    surrogate = _surrogate(GAUSSIAN_PROCESS)
    assert surrogate.create(first_configurations, first_labels)

    assert surrogate.create(last_configurations, last_labels)

    _assert_results(surrogate.measured_results(), last_labels)
