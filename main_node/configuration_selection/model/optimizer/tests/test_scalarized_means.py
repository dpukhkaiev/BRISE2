import numpy as np
import pandas as pd
import pytest

from configuration_selection.model.optimizer.optimizer_orchestrator import OptimizerOrchestrator
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter

# A scalarizer on the optimizer weights the means a probabilistic surrogate predicts, not their standard deviations.

REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
OBJECTIVES = Objectives.from_description({
    name: {"Name": name, "DataType": "float", "Minimization": True, "MinExpectedValue": 0,
           "MaxExpectedValue": float("inf")} for name in ("Y1", "Y2")})
GAUSSIAN_PROCESS = {"Instance": {"GaussianProcessRegressor": {
    "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}}
WEIGHTED_SUM = {"ValueScalarizator": {"WeightedSum": {"Weights": [2, 1], "Type": "weighted_sum"}}}
# MOEA with a single-objective algorithm: the weighted sum is one criterion
OPTIMIZERS = {
    "random_search": {"RandomSearch": {"SamplingSize": 60, "Type": "random_search"}},
    "moea": {"MOEA": {"Generations": 2, "PopulationSize": 10, "Algorithms": {"SADE": {"MultiObjective": False}},
                      "Type": "moea"}},
}
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits


@pytest.mark.parametrize("optimizer_instance", OPTIMIZERS.values(), ids=OPTIMIZERS.keys())
def test_a_scalarizer_on_the_optimizer_ranks_the_candidates_by_the_weighted_sum_of_the_predicted_means(
        optimizer_instance):
    rng = np.random.default_rng(0)
    measured = pd.DataFrame({hp.name: rng.uniform(0, 1, 30) for hp in REGION})
    labels = pd.DataFrame({"Y1": np.sin(3 * measured["x1"]) + np.cos(4 * measured["x2"]),
                           "Y2": (measured["x1"] - 0.3) ** 2 + measured["x2"]})
    surrogate = SurrogateOrchestrator().get_surrogate(GAUSSIAN_PROCESS, REGION, OBJECTIVES)
    assert surrogate.create(measured, labels)
    optimizer = OptimizerOrchestrator().get_optimizer(
        {"Instance": optimizer_instance, "ValueTransformers": WEIGHTED_SUM}, REGION, OBJECTIVES)

    result = optimizer.optimize(surrogate)

    weighted_sum = optimizer.resolve_criteria(surrogate)[0].name
    means = surrogate.predict_batch(result[[hp.name for hp in REGION]])[
        [criterion.name for criterion in surrogate.output_criteria()]]
    expected = optimizer.value_transformers[0].transform(means, surrogate.output_criteria())[weighted_sum]
    np.testing.assert_allclose(result[weighted_sum].to_numpy(), expected.to_numpy(), rtol=FLOAT_TOLERANCE)
    assert result[weighted_sum].is_monotonic_increasing  # a weighted sum is minimized: the best candidate first
