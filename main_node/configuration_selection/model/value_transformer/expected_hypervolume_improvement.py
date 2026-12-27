import numpy as np
import pandas as pd
from scipy.stats import norm
from typing import Dict, Optional, Sequence, Tuple

from configuration_selection.model import hypervolume
from configuration_selection.model.hypervolume import ExactBoxDecomposition, reference_point
from configuration_selection.model.value_transformer.acquisition_function_abs import AcquisitionFunction
from core_entities.objectives import Criterion, Objectives, values_to_minimize


class ExpectedHypervolumeImprovement(AcquisitionFunction):
    """
    Scores a candidate by the hypervolume its point adds to the front of the measured results on average. The surrogate
    also predicts a standard deviation of each value, so the point is uncertain: a normal distribution of each
    criterion, the criteria independent. With one criterion, the score is the expected improvement over the best
    measured result. The higher, the better. It reads each criterion's mean and its standard deviation, std(criterion).
    """
    # how many arrays of candidates × boxes × criteria its expected improvement holds at once, at most; the candidates
    # are chunked so that these arrays take no more than hypervolume.CHUNK_BYTES together
    _ARRAYS_AT_ONCE = 10

    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)
        self._criteria: Tuple[Criterion, ...] = ()
        self._decomposition: Optional[ExactBoxDecomposition] = None

    def transform_criteria(self, criteria: Optional[Sequence[Criterion]]) -> Tuple[Criterion, ...]:
        # named after the incoming criteria, or after the objectives if None comes in; the criteria are checked when
        # values are transformed
        inputs = self.objectives if criteria is None else criteria
        return (Criterion.derived("ehvi", inputs, minimization=False),)

    def prepare(self, criteria: Optional[Tuple[Criterion, ...]], measured_results: pd.DataFrame) -> None:
        """
        Cuts the region that the front of the measured results does not dominate, up to the reference point beyond the
        front, into the boxes the candidates are scored in, each criterion in its own direction.
        :param criteria: the criteria the surrogate declares, with their directions.
        :param measured_results: the results of the configurations the surrogate was built on, after its value
        transformers, a column per criterion.
        :raises ValueError: if the surrogate declares no criteria.
        """
        if criteria is None:
            raise ValueError(f"{type(self).__name__} scores the normal distribution predicted for each criterion, and "
                             f"the surrogate declares no criteria: a probabilistic surrogate declares the objectives it "
                             f"predicts.")
        self._criteria = tuple(criteria)
        results = values_to_minimize(measured_results, self._criteria)
        reference = reference_point(results) if results.shape[1] > 1 else None
        self._decomposition = ExactBoxDecomposition(results, reference)

    def _transform(self, objective_function_values: pd.DataFrame) -> pd.DataFrame:
        deviations = [Criterion.derived("std", [criterion], minimization=True).name for criterion in self._criteria]
        missing = [name for name in deviations if name not in objective_function_values.columns]
        if missing:
            raise ValueError(f"{type(self).__name__} scores the normal distribution predicted for each criterion, and "
                             f"the prediction has no standard deviation {missing}: a probabilistic surrogate predicts "
                             f"one with each mean.")
        means = values_to_minimize(objective_function_values, self._criteria)
        sds = objective_function_values[deviations].to_numpy(dtype=float)
        scores = self._expected_improvement(means, sds)
        column = self.transform_criteria(self._criteria)[0].name
        return pd.DataFrame({column: scores}, index=objective_function_values.index)

    def _expected_improvement(self, means: np.ndarray, sds: np.ndarray) -> np.ndarray:
        """
        :param means: the means of the candidates' normal distributions, one row per candidate, a column per criterion,
        every criterion minimized.
        :param sds: their standard deviations, positive, shaped as the means.
        :return: the hypervolume each candidate's point adds to the front on average: the sum over the boxes of the
        product of the expected widths it dominates. The candidates are scored a chunk at a time, so that a chunk's
        arrays stay within hypervolume.CHUNK_BYTES (one candidate at least).
        """
        lower, upper = self._decomposition.box_bounds
        bytes_per_candidate = self._ARRAYS_AT_ONCE * lower.size * np.dtype(float).itemsize
        size = max(1, hypervolume.CHUNK_BYTES // bytes_per_candidate)
        scores = np.empty(len(means))
        for start in range(0, len(means), size):
            chunk_means, chunk_sds = means[start:start + size, None, :], sds[start:start + size, None, :]
            # the expected width dominated between a box's bounds l and u: E[(u - Y)^+] - E[(l - Y)^+]
            widths = (_expected_improvement_below(upper, chunk_means, chunk_sds)
                      - _expected_improvement_below(lower, chunk_means, chunk_sds))
            # the product over the criteria (axis 2): the expected volume each candidate dominates in each box; the sum
            # over the boxes (axis 1), which are disjoint: the candidate's score
            scores[start:start + size] = widths.prod(axis=2).sum(axis=1)
        return scores


def _expected_improvement_below(bounds: np.ndarray, means: np.ndarray, sds: np.ndarray) -> np.ndarray:
    """
    :return: E[(bound - Y)^+] of each bound for Y normal with the means and standard deviations (expected improvement's
    closed form); 0 at a bound of minus infinity.
    """
    with np.errstate(invalid="ignore"):  # a bound of minus infinity gives infinity times 0, replaced below
        z = (bounds - means) / sds
        values = (bounds - means) * norm.cdf(z) + sds * norm.pdf(z)
    return np.where(np.isneginf(bounds), 0.0, values)
