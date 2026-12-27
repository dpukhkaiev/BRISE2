"""
The hypervolume that candidates add to the front of the measured results, every criterion minimized.

A point is a value of each criterion, predicted for a candidate.
"""
import warnings
from typing import Optional, Tuple

import numpy as np
import pygmo as pg
from optuna._hypervolume import get_non_dominated_box_bounds

# the most memory, in bytes, that scoring candidates may use; above it, the candidates are scored in chunks
CHUNK_BYTES = 2 ** 27
# the fraction of the front's spread by which the reference point lies beyond the front's nadir, in each criterion;
# the spread is the front's range, or for a front of one point its absolute value
SPREAD_FRACTION = 0.1
# the smallest spread the fraction is taken of: a smaller spread counts as this
MINIMAL_SPREAD = 1e-7


def reference_point(results: np.ndarray) -> np.ndarray:
    """
    :param results: the measured results, one row per result, a column per criterion, every criterion minimized.
    :return: the point the hypervolume is measured against.
    """
    unique = np.unique(results, axis=0)
    front = unique if len(unique) == 1 else unique[pg.fast_non_dominated_sorting(unique.tolist())[0][0]]
    nadir = front.max(axis=0)
    spread = np.abs(nadir) if len(front) == 1 else nadir - front.min(axis=0)
    return nadir + SPREAD_FRACTION * np.maximum(spread, MINIMAL_SPREAD)


class ExactBoxDecomposition:
    """
    The region below the reference point that the front of the measured results does not dominate, cut into disjoint
    boxes, every criterion minimized. A point improves the front by the volume it dominates in the boxes. With one
    criterion the region is one box, from minus infinity up to the best measured result.
    """
    # how many arrays of candidates × boxes × criteria its improvement holds at once, at most; the candidates are
    # chunked so that these arrays take no more than CHUNK_BYTES together
    _ARRAYS_AT_ONCE = 3

    def __init__(self, results: np.ndarray, reference: Optional[np.ndarray]):
        """
        :param results: the measured results, one row per result, a column per criterion, every criterion minimized; a
        result the others dominate adds nothing.
        :param reference: the point the region ends at, beyond the front in every criterion; None with one criterion.
        :raises ValueError: if a reference point comes with one criterion, or none with several.
        """
        criteria = results.shape[1]
        if (reference is None) != (criteria == 1):
            given = "none" if reference is None else "one"
            raise ValueError(f"{type(self).__name__} takes a reference point with several criteria and none with one; "
                             f"{given} was given with {criteria}.")
        if reference is None:
            self._lower, self._upper = np.array([[-np.inf]]), results.min(axis=0, keepdims=True)
        else:
            with warnings.catch_warnings():
                # Optuna's warning that the decomposition is slow beyond 4 criteria is not shown
                warnings.filterwarnings("ignore", message="Box decomposition", category=UserWarning)
                self._lower, self._upper = get_non_dominated_box_bounds(results, reference)

    @property
    def box_bounds(self) -> Tuple[np.ndarray, np.ndarray]:
        """
        :return: the lower and the upper bounds of the boxes, one row per box, a column per criterion; a lower bound can
        be minus infinity.
        """
        return self._lower, self._upper

    def improvement(self, points: np.ndarray) -> np.ndarray:
        """
        :param points: the candidates' points, one row per candidate, a column per criterion, every criterion minimized.
        :return: the hypervolume each point adds to the front: 0 for a point the front dominates or one beyond the
        reference point. The points are scored a chunk at a time, so that a chunk's arrays stay within CHUNK_BYTES (one
        point at least).
        """
        bytes_per_point = self._ARRAYS_AT_ONCE * self._lower.size * np.dtype(float).itemsize
        size = max(1, CHUNK_BYTES // bytes_per_point)
        improvements = np.empty(len(points))
        for start in range(0, len(points), size):
            chunk = points[start:start + size, None, :]  # points × 1 × criteria, against boxes × criteria
            widths = np.clip(self._upper - np.maximum(self._lower, chunk), 0, None)
            # the product over the criteria (axis 2): the volume each point dominates in each box; the sum over the
            # boxes (axis 1), which are disjoint: the point's improvement
            improvements[start:start + size] = widths.prod(axis=2).sum(axis=1)
        return improvements
