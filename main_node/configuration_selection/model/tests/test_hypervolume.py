import numpy as np
import pygmo as pg
import pytest

from configuration_selection.model import hypervolume
from configuration_selection.model.hypervolume import ExactBoxDecomposition, reference_point


CRITERIA_COUNTS = (2, 3, 5)
MEASURED_COUNT = 20
REFERENCE = 1.1  # beyond every measured result in every criterion: the results lie in [0, 1)
FLOAT_TOLERANCE = np.sqrt(np.finfo(float).eps)  # computed floats agree to about half their digits
POINTS = 7  # a prime: every chunk size from 2 to 6 leaves a remainder


def _measured(criteria_count: int, rng: np.random.Generator) -> np.ndarray:
    return rng.uniform(0, 1, (MEASURED_COUNT, criteria_count))


def _front(results: np.ndarray) -> np.ndarray:
    return results[pg.fast_non_dominated_sorting(results.tolist())[0][0]]


def _exclusive_hypervolume(point: np.ndarray, front: np.ndarray, reference: np.ndarray) -> float:
    """pygmo's hypervolume that the point adds to the front; pygmo takes points below the reference point only."""
    if np.any(point >= reference):
        return 0.0
    return pg.hypervolume(np.vstack([front, point])).exclusive(len(front), reference)


@pytest.mark.parametrize("criteria_count", CRITERIA_COUNTS)
def test_the_improvement_of_a_point_is_the_hypervolume_it_adds_to_the_front(criteria_count):
    rng = np.random.default_rng(criteria_count)
    results = _measured(criteria_count, rng)
    front = _front(results)
    reference = np.full(criteria_count, REFERENCE)
    # from a range below the measured results up to the reference point: points that improve the front, beyond its best
    # values too, and points it dominates
    points = rng.uniform(-1, REFERENCE, (50, criteria_count))

    improvements = ExactBoxDecomposition(results, reference).improvement(points)

    expected = [_exclusive_hypervolume(point, front, reference) for point in points]
    tolerance = FLOAT_TOLERANCE * pg.hypervolume(front).compute(reference)  # on the scale of the front's hypervolume
    np.testing.assert_allclose(improvements, expected, rtol=0, atol=tolerance)


@pytest.mark.parametrize("criteria_count", CRITERIA_COUNTS)
def test_a_point_the_front_dominates_or_beyond_the_reference_point_improves_nothing(criteria_count):
    results = _measured(criteria_count, np.random.default_rng(criteria_count))
    front = _front(results)
    reference = np.full(criteria_count, REFERENCE)
    nadir = front.max(axis=0)  # dominated by every point of the front
    beyond = front.min(axis=0)  # the front's best values, the first moved beyond the reference point by its range
    beyond[0] = REFERENCE + np.ptp(results[:, 0])
    points = np.vstack([front[0], nadir, beyond])  # a point of the front adds nothing to it

    improvements = ExactBoxDecomposition(results, reference).improvement(points)

    assert improvements.tolist() == [0.0, 0.0, 0.0]


def test_with_one_criterion_a_point_improves_by_how_far_it_lies_below_the_best_measured_result():
    results = np.array([[0.3], [0.1], [0.2]])
    best = results.min()
    distance = 0.05
    points = np.array([[best - distance], [best], [best + distance]])  # below, at and above the best measured result

    improvements = ExactBoxDecomposition(results, None).improvement(points)

    assert improvements.tolist() == pytest.approx([distance, 0.0, 0.0])


@pytest.mark.parametrize("results, reference", [
    (np.array([[0.3], [0.1]]), np.array([REFERENCE])),
    (np.array([[0.3, 0.1], [0.1, 0.3]]), None),
], ids=["a_reference_point_with_one_criterion", "no_reference_point_with_two"])
def test_a_reference_point_is_taken_with_several_criteria_only(results, reference):
    with pytest.raises(ValueError, match="ExactBoxDecomposition"):
        ExactBoxDecomposition(results, reference)


def test_the_improvement_of_a_point_does_not_depend_on_the_points_scored_with_it(monkeypatch):
    rng = np.random.default_rng(2)
    results = _measured(2, rng)
    reference = np.full(2, REFERENCE)
    # below every measured result: each point improves the front, by an improvement of its own
    points = rng.uniform(-1, 0, (POINTS, 2))
    alone = np.array([ExactBoxDecomposition(results, reference).improvement(points[[i]])[0] for i in range(POINTS)])
    module_budget = hypervolume.CHUNK_BYTES

    # budgets from 1 byte up to the module's own, each set before the decomposition is built: chunks of one point up
    # to all of them
    budget = 1
    while budget <= module_budget:
        monkeypatch.setattr(hypervolume, "CHUNK_BYTES", budget)

        together = ExactBoxDecomposition(results, reference).improvement(points)

        np.testing.assert_allclose(together, alone, rtol=0, atol=FLOAT_TOLERANCE * alone.max(),
                                   err_msg=f"CHUNK_BYTES = {budget}")
        budget *= 2


@pytest.mark.parametrize("results, expected", [
    # the front's nadir (3, 4), the dominated (4, 5) aside, moved beyond it by a tenth of the front's spread (3, 3)
    (np.array([[0.0, 4.0], [1.0, 2.0], [3.0, 1.0], [4.0, 5.0]]), [3.3, 4.3]),
    # a front of one point, measured twice: its spread is its absolute value (2, 5)
    (np.array([[2.0, -5.0], [2.0, -5.0]]), [2.2, -4.5]),
    # no spread and a nadir of 0 in the first criterion: a spread below 1e-7 counts as 1e-7
    (np.array([[0.0, 1.0, 2.0], [0.0, 2.0, 1.0]]), [1e-8, 2.1, 2.1]),
], ids=["a_front_of_several_points", "a_front_of_one_point", "a_criterion_without_spread"])
def test_the_reference_point_is_the_nadir_of_the_front_of_the_results_moved_beyond_it_by_a_tenth_of_its_spread(
        results, expected):
    np.testing.assert_allclose(reference_point(results), expected, rtol=FLOAT_TOLERANCE)
