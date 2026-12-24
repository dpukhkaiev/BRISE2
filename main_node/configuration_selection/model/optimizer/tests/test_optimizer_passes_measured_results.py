import numpy as np
import pandas as pd
import pytest
from typing import Optional, Sequence, Tuple

from configuration_selection.model.optimizer.optimizer_abs import Optimizer
from configuration_selection.model.optimizer.optimizer_orchestrator import OptimizerOrchestrator
from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from configuration_selection.model.value_transformer.acquisition_function_abs import AcquisitionFunction
from core_entities.objectives import Criterion, Objectives
from core_entities.search_space import FloatHyperparameter

# An optimizer passes its value transformers the measured results of the surrogate it ranks for, on every optimization;
# an acquisition function compares candidates with them.

REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
OBJECTIVES = Objectives.from_description({"Y1": {"Name": "Y1", "DataType": "float", "Minimization": True,
                                                 "MinExpectedValue": 0, "MaxExpectedValue": float("inf")}})
GAUSSIAN_PROCESS = {"Instance": {"GaussianProcessRegressor": {
    "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}}
# MOEA with a single-objective algorithm: an acquisition function gives one criterion
OPTIMIZERS = {
    "random_search": {"RandomSearch": {"SamplingSize": 60, "Type": "random_search"}},
    "moea": {"MOEA": {"Generations": 2, "PopulationSize": 10, "Algorithms": {"SADE": {"MultiObjective": False}},
                      "Type": "moea"}},
}
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits


class ImprovementOverTheBest(AcquisitionFunction):
    """Scores a candidate by how far its predicted mean lies below the best measured result, the higher the better."""

    def transform_criteria(self, criteria: Optional[Sequence[Criterion]]) -> Tuple[Criterion, ...]:
        return (Criterion.derived("improvement", self.objectives, minimization=False),)

    def _transform(self, objective_function_values: pd.DataFrame) -> pd.DataFrame:
        name = self.objectives.names[0]
        best = self.measured_results[name].min()
        return pd.DataFrame({self.transform_criteria(None)[0].name: best - objective_function_values[name].to_numpy()})


def _labels(configurations: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"Y1": np.sin(3 * configurations["x1"]) + np.cos(4 * configurations["x2"])})


def _fitted(labels_shift: float) -> Tuple[Surrogate, pd.DataFrame]:
    rng = np.random.default_rng(0)
    configurations = pd.DataFrame({hp.name: rng.uniform(0, 1, 30) for hp in REGION})
    labels = _labels(configurations) + labels_shift
    surrogate = SurrogateOrchestrator().get_surrogate(GAUSSIAN_PROCESS, REGION, OBJECTIVES)
    assert surrogate.create(configurations, labels)
    return surrogate, labels


def _optimizer(optimizer_instance) -> Optimizer:
    optimizer = OptimizerOrchestrator().get_optimizer({"Instance": optimizer_instance}, REGION, OBJECTIVES)
    # set directly: the orchestrator loads a value transformer by its Type from the folder of value transformers
    optimizer.value_transformers = [ImprovementOverTheBest({"ImprovementOverTheBest": {}}, OBJECTIVES)]
    return optimizer


def _assert_scored_against_the_best_measured_result(optimizer: Optimizer, surrogate: Surrogate, labels: pd.DataFrame,
                                                    result: pd.DataFrame):
    improvement = optimizer.resolve_criteria(surrogate)[0].name
    means = surrogate.predict_batch(result[[hp.name for hp in REGION]])["Y1"]
    expected = labels["Y1"].min() - means
    tolerance = FLOAT_TOLERANCE * np.ptp(labels["Y1"])  # on the scale of the measured results
    np.testing.assert_allclose(result[improvement].to_numpy(), expected.to_numpy(), rtol=0, atol=tolerance)


@pytest.mark.parametrize("optimizer_instance", OPTIMIZERS.values(), ids=OPTIMIZERS.keys())
def test_an_optimizer_passes_its_acquisition_function_the_measured_results_of_each_surrogate_it_ranks_for(
        optimizer_instance):
    first, first_labels = _fitted(labels_shift=0)
    # the same configurations, measured a spread higher: every result of the later build differs from the first's
    later, later_labels = _fitted(labels_shift=np.ptp(first_labels["Y1"]))
    optimizer = _optimizer(optimizer_instance)

    first_result = optimizer.optimize(first)
    later_result = optimizer.optimize(later)

    _assert_scored_against_the_best_measured_result(optimizer, first, first_labels, first_result)
    _assert_scored_against_the_best_measured_result(optimizer, later, later_labels, later_result)
