import numpy as np
import pandas as pd
import pygmo as pg
import pytest
from typing import Callable, List, Tuple

from configuration_selection.model import hypervolume
from configuration_selection.model.hypervolume import reference_point
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from configuration_selection.model.value_transformer.expected_hypervolume_improvement import (
    ExpectedHypervolumeImprovement)
from core_entities.objectives import Criterion, Objectives
from core_entities.search_space import FloatHyperparameter

# Expected hypervolume improvement scores a candidate by the hypervolume that the normal distributions, predicted for
# it, are expected to add to the front of the measured results, each criterion in its own direction.

DESCRIPTION = {"ExpectedHypervolumeImprovement": {"Type": "expected_hypervolume_improvement"}}
# measured results, all on the front, with a range of 1 in each objective; (0.25, 0.25) lies beyond the front,
# (0.75, 0.75) is dominated by (0.5, 0.5)
FRONT = pd.DataFrame({"Y1": [0.0, 0.5, 1.0], "Y2": [1.0, 0.5, 0.0]})
BEYOND, DOMINATED = [0.25, 0.25], [0.75, 0.75]
REGION = (FloatHyperparameter("x1", 0, 0.0, 1.0), FloatHyperparameter("x2", 0, 0.0, 1.0))
SCALARIZED_GAUSSIAN_PROCESS = {
    "Instance": {"GaussianProcessRegressor": {
        "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
        "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}},
    "ValueTransformers": {"ValueScalarizator": {"WeightedSum": {"Weights": [2, 1], "Type": "weighted_sum"}}},
}
CRITERIA_COUNTS = (2, 3, 5)
MEASURED_COUNT = 20  # results drawn in [0, 1) in each criterion
# the standard deviations of predicted candidates: a twentieth to three tenths of the results' range
SMALLEST_SD, LARGEST_SD = 0.05, 0.3
# float precision on the results' range: a normal distribution this narrow is its mean, as far as floats can tell
CERTAIN_SD = np.finfo(float).eps
DRAWS = 4000
STANDARD_ERRORS = 3  # a Monte Carlo estimate lies within three of its standard errors of its mean in 99.7% of cases
CANDIDATES = 7  # a prime: every chunk size from 2 to 6 leaves a remainder
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits


def _objectives(*minimizations) -> Objectives:
    return Objectives.from_description({
        f"Y{i + 1}": {"Name": f"Y{i + 1}", "DataType": "float", "Minimization": m,
                      "MinExpectedValue": 0, "MaxExpectedValue": float("inf")} for i, m in enumerate(minimizations)})


def _names(count: int) -> List[str]:
    return [f"Y{i + 1}" for i in range(count)]


def _prepared(objectives: Objectives, criteria: Tuple[Criterion, ...],
             measured_results: pd.DataFrame) -> ExpectedHypervolumeImprovement:
    function = ExpectedHypervolumeImprovement(DESCRIPTION, objectives)
    function.prepare(criteria, measured_results)
    return function


def _prediction(means, sds) -> pd.DataFrame:
    """A probabilistic surrogate's prediction of Y1, Y2, …: the mean and the standard deviation of each."""
    means, sds = np.asarray(means, dtype=float), np.asarray(sds, dtype=float)
    names = _names(means.shape[1])
    return pd.DataFrame(means, columns=names).join(pd.DataFrame(sds, columns=[f"std({name})" for name in names]))


def _scores(function: ExpectedHypervolumeImprovement, criteria: Tuple[Criterion, ...],
            prediction: pd.DataFrame) -> np.ndarray:
    return function.transform(prediction, criteria)[function.transform_criteria(criteria)[0].name].to_numpy()


def _scores_of_minimized(results: np.ndarray, means: np.ndarray, sds: np.ndarray) -> np.ndarray:
    """The candidates' scores by a function prepared for the results, every criterion minimized."""
    objectives = _objectives(*[True] * results.shape[1])
    function = _prepared(objectives, tuple(objectives), pd.DataFrame(results, columns=_names(results.shape[1])))
    return _scores(function, tuple(objectives), _prediction(means, sds))


def _front(results: np.ndarray) -> np.ndarray:
    return results[pg.fast_non_dominated_sorting(results.tolist())[0][0]]


def _exclusive_hypervolume(point: np.ndarray, front: np.ndarray, reference: np.ndarray) -> float:
    """pygmo's hypervolume that the point adds to the front; pygmo takes points below the reference point only."""
    if np.any(point >= reference):
        return 0.0
    return pg.hypervolume(np.vstack([front, point])).exclusive(len(front), reference)


def _monte_carlo(improvement_of: Callable[[np.ndarray], float], means: np.ndarray, sds: np.ndarray,
                 rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray]:
    """
    :return: for each candidate, the mean improvement of draws of its normal distributions, and the standard error of
    that mean.
    """
    estimates, errors = [], []
    for mean, sd in zip(means, sds):
        improvements = [improvement_of(mean + sd * z) for z in rng.standard_normal((DRAWS, len(mean)))]
        estimates.append(np.mean(improvements))
        errors.append(np.std(improvements) / np.sqrt(DRAWS))
    return np.array(estimates), np.array(errors)


def test_a_candidate_predicted_beyond_the_front_scores_above_a_dominated_one():
    objectives = _objectives(True, True)
    function = _prepared(objectives, tuple(objectives), FRONT)
    sd = 0.1  # a tenth of the front's range, for both candidates

    scores = _scores(function, tuple(objectives), _prediction([BEYOND, DOMINATED], [[sd, sd], [sd, sd]]))

    assert scores[0] > scores[1]


def test_at_the_same_dominated_mean_the_more_uncertain_candidate_scores_higher():
    objectives = _objectives(True, True)
    function = _prepared(objectives, tuple(objectives), FRONT)
    certain, uncertain = 0.1, 0.3  # a tenth and three tenths of the front's range

    scores = _scores(function, tuple(objectives),
                     _prediction([DOMINATED, DOMINATED], [[certain, certain], [uncertain, uncertain]]))

    assert scores[1] > scores[0]


def test_a_maximized_criterion_scores_as_its_negation_minimized():
    rng = np.random.default_rng(0)
    first, second = rng.uniform(0, 1, MEASURED_COUNT), rng.uniform(0, 1, MEASURED_COUNT)
    means, sds = rng.uniform(0, 1, (50, 2)), rng.uniform(SMALLEST_SD, LARGEST_SD, (50, 2))
    maximizing, minimizing = _objectives(True, False), _objectives(True, True)
    maximized = _prepared(maximizing, tuple(maximizing), pd.DataFrame({"Y1": first, "Y2": second}))
    negated = _prepared(minimizing, tuple(minimizing), pd.DataFrame({"Y1": first, "Y2": -second}))

    scores = _scores(maximized, tuple(maximizing), _prediction(means, sds))

    expected = _scores(negated, tuple(minimizing), _prediction(means * [1, -1], sds))
    np.testing.assert_allclose(scores, expected, rtol=0, atol=FLOAT_TOLERANCE * expected.max())


def test_a_scalarizing_surrogate_is_scored_by_the_mean_and_standard_deviation_of_its_weighted_sum():
    objectives = _objectives(True, True)
    rng = np.random.default_rng(0)
    measured = pd.DataFrame({hp.name: rng.uniform(0, 1, 30) for hp in REGION})
    labels = pd.DataFrame({"Y1": np.sin(3 * measured["x1"]) + np.cos(4 * measured["x2"]),
                           "Y2": (measured["x1"] - 0.3) ** 2 + measured["x2"]})
    surrogate = SurrogateOrchestrator().get_surrogate(SCALARIZED_GAUSSIAN_PROCESS, REGION, objectives)
    assert surrogate.create(measured, labels)
    function = _prepared(objectives, surrogate.output_criteria(), surrogate.measured_results())
    predicted = surrogate.predict_batch(pd.DataFrame({hp.name: rng.uniform(0, 1, 50) for hp in REGION}))

    transformed = function.transform(predicted, surrogate.output_criteria())

    criteria = function.transform_criteria(surrogate.output_criteria())
    assert [(criterion.name, criterion.minimization) for criterion in criteria] == [
        ("ehvi(weighted_sum(Y1,Y2))", False)]
    assert list(transformed.columns) == [criteria[0].name]
    # the scores of a minimized objective of the same values: the measured weighted sums, and the mean and standard
    # deviation predicted for the weighted sum
    weighted_sum = surrogate.output_criteria()[0].name
    single = _objectives(True)
    same_values = _prepared(single, tuple(single), pd.DataFrame({"Y1": surrogate.measured_results()[weighted_sum]}))
    expected = _scores(same_values, tuple(single),
                       _prediction(predicted[[weighted_sum]], predicted[[f"std({weighted_sum})"]]))
    np.testing.assert_allclose(transformed[criteria[0].name].to_numpy(), expected, rtol=0,
                               atol=FLOAT_TOLERANCE * expected.max())


def test_a_prediction_without_a_standard_deviation_fails_naming_the_function():
    objectives = _objectives(True, True)
    function = _prepared(objectives, tuple(objectives), FRONT)

    with pytest.raises(ValueError, match="ExpectedHypervolumeImprovement"):
        function.transform(pd.DataFrame({"Y1": [BEYOND[0]], "Y2": [BEYOND[1]]}), tuple(objectives))  # means only


def test_a_surrogate_that_declares_no_criteria_fails_naming_the_function():
    function = ExpectedHypervolumeImprovement(DESCRIPTION, _objectives(True, True))

    with pytest.raises(ValueError, match="ExpectedHypervolumeImprovement"):
        function.prepare(None, FRONT)


@pytest.mark.parametrize("criteria_count", CRITERIA_COUNTS)
def test_the_score_is_the_mean_improvement_of_draws_of_the_candidates(criteria_count):
    rng = np.random.default_rng(criteria_count)
    results = rng.uniform(0, 1, (MEASURED_COUNT, criteria_count))
    front, reference = _front(results), reference_point(results)
    sds = rng.uniform(SMALLEST_SD, LARGEST_SD, (5, criteria_count))
    # candidates predicted at points of the front, moved by up to one standard deviation either way in each criterion:
    # some of their draws improve the front, and some of these predictions are dominated
    means = front[rng.integers(0, len(front), 5)] + sds * rng.uniform(-1, 1, (5, criteria_count))

    scores = _scores_of_minimized(results, means, sds)

    estimates, errors = _monte_carlo(lambda point: _exclusive_hypervolume(point, front, reference), means, sds, rng)
    np.testing.assert_array_less(np.abs(scores - estimates), STANDARD_ERRORS * errors)


@pytest.mark.parametrize("criteria_count", CRITERIA_COUNTS)
def test_the_score_of_a_certain_prediction_is_the_improvement_of_its_mean(criteria_count):
    rng = np.random.default_rng(criteria_count)
    results = rng.uniform(0, 1, (MEASURED_COUNT, criteria_count))
    front, reference = _front(results), reference_point(results)
    # from a range below the measured results up to the reference point: means that improve the front, beyond its best
    # values too, and means it dominates
    means = rng.uniform(-1, reference, (50, criteria_count))

    scores = _scores_of_minimized(results, means, np.full_like(means, CERTAIN_SD))

    expected = [_exclusive_hypervolume(mean, front, reference) for mean in means]
    tolerance = FLOAT_TOLERANCE * pg.hypervolume(front).compute(reference)  # on the scale of the front's hypervolume
    np.testing.assert_allclose(scores, expected, rtol=0, atol=tolerance)


def test_with_one_criterion_the_score_is_the_mean_improvement_of_draws_of_the_candidates():
    rng = np.random.default_rng(1)
    results = rng.uniform(0, 1, (MEASURED_COUNT, 1))
    best = results.min()
    sds = rng.uniform(SMALLEST_SD, LARGEST_SD, (5, 1))
    # candidates predicted within one standard deviation of the best measured result
    means = best + sds * rng.uniform(-1, 1, (5, 1))

    scores = _scores_of_minimized(results, means, sds)

    estimates, errors = _monte_carlo(lambda point: max(best - point[0], 0.0), means, sds, rng)
    np.testing.assert_array_less(np.abs(scores - estimates), STANDARD_ERRORS * errors)


def test_a_candidates_score_does_not_depend_on_the_candidates_scored_with_it(monkeypatch):
    rng = np.random.default_rng(2)
    results = rng.uniform(0, 1, (MEASURED_COUNT, 2))
    # below every measured result: each candidate improves the front, by a score of its own
    means = rng.uniform(-1, 0, (CANDIDATES, 2))
    sds = rng.uniform(SMALLEST_SD, LARGEST_SD, (CANDIDATES, 2))
    alone = np.array([_scores_of_minimized(results, means[[i]], sds[[i]])[0] for i in range(CANDIDATES)])
    module_budget = hypervolume.CHUNK_BYTES

    # budgets from 1 byte up to the module's own, each set before the function is prepared: chunks of one candidate up
    # to all of them
    budget = 1
    while budget <= module_budget:
        monkeypatch.setattr(hypervolume, "CHUNK_BYTES", budget)

        together = _scores_of_minimized(results, means, sds)

        np.testing.assert_allclose(together, alone, rtol=0, atol=FLOAT_TOLERANCE * alone.max(),
                                   err_msg=f"CHUNK_BYTES = {budget}")
        budget *= 2
