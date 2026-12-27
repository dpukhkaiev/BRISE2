import numpy as np
import pandas as pd
import pytest
from typing import Tuple

from configuration_selection.model.optimizer.optimizer_abs import Optimizer
from configuration_selection.model.optimizer.optimizer_orchestrator import OptimizerOrchestrator
from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from configuration_selection.model.value_transformer.expected_hypervolume_improvement import (
    ExpectedHypervolumeImprovement)
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter

# An optimizer prepares its acquisition functions for the surrogate it ranks for, on every optimization: from the
# criteria the surrogate declares and the results it was built on.

REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
OBJECTIVES = Objectives.from_description({
    name: {"Name": name, "DataType": "float", "Minimization": True, "MinExpectedValue": 0,
           "MaxExpectedValue": float("inf")} for name in ("Y1", "Y2")})
GAUSSIAN_PROCESS = {"Instance": {"GaussianProcessRegressor": {
    "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}}
EXPECTED_HYPERVOLUME_IMPROVEMENT = {"ExpectedHypervolumeImprovement": {"Type": "expected_hypervolume_improvement"}}
# MOEA with a single-objective algorithm: an acquisition function gives one criterion
OPTIMIZERS = {
    "random_search": {"RandomSearch": {"SamplingSize": 60, "Type": "random_search"}},
    "moea": {"MOEA": {"Generations": 2, "PopulationSize": 10, "Algorithms": {"SADE": {"MultiObjective": False}},
                      "Type": "moea"}},
}
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits


def _measured() -> Tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(0)
    configurations = pd.DataFrame({hp.name: rng.uniform(0, 1, 30) for hp in REGION})
    labels = pd.DataFrame({"Y1": np.sin(3 * configurations["x1"]) + np.cos(4 * configurations["x2"]),
                           "Y2": (configurations["x1"] - 0.3) ** 2 + configurations["x2"]})
    return configurations, labels


def _fitted(configurations: pd.DataFrame, labels: pd.DataFrame) -> Surrogate:
    surrogate = SurrogateOrchestrator().get_surrogate(GAUSSIAN_PROCESS, REGION, OBJECTIVES)
    assert surrogate.create(configurations, labels)
    return surrogate


def _assert_scored_by_a_function_prepared_for(surrogate: Surrogate, optimizer: Optimizer, result: pd.DataFrame):
    score = optimizer.resolve_criteria(surrogate)[0].name
    function = ExpectedHypervolumeImprovement(EXPECTED_HYPERVOLUME_IMPROVEMENT, OBJECTIVES)
    function.prepare(surrogate.output_criteria(), surrogate.measured_results())
    predicted = surrogate.predict_batch(result[[hp.name for hp in REGION]])
    expected = function.transform(predicted, surrogate.output_criteria())[score].to_numpy()
    tolerance = FLOAT_TOLERANCE * expected.max()  # on the scale of the scores
    np.testing.assert_allclose(result[score].to_numpy(), expected, rtol=0, atol=tolerance)


@pytest.mark.parametrize("optimizer_instance", OPTIMIZERS.values(), ids=OPTIMIZERS.keys())
def test_an_optimizer_prepares_its_acquisition_function_for_each_surrogate_it_ranks_for(optimizer_instance):
    configurations, labels = _measured()
    first = _fitted(configurations, labels)
    # the same configurations, measured a spread higher in each objective: every result of the later build differs
    # from the first's
    later = _fitted(configurations, labels + (labels.max() - labels.min()))
    optimizer = OptimizerOrchestrator().get_optimizer(
        {"Instance": optimizer_instance,
         "ValueTransformers": {"AcquisitionFunction": EXPECTED_HYPERVOLUME_IMPROVEMENT}}, REGION, OBJECTIVES)

    first_result = optimizer.optimize(first)
    later_result = optimizer.optimize(later)

    _assert_scored_by_a_function_prepared_for(first, optimizer, first_result)
    _assert_scored_by_a_function_prepared_for(later, optimizer, later_result)
