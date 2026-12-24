import numpy as np
import pandas as pd
import pytest
from typing import Dict, Tuple

from configuration_selection.model.optimizer.optimizer_abs import Optimizer
from configuration_selection.model.optimizer.optimizer_orchestrator import OptimizerOrchestrator
from configuration_selection.model.optimizer.random_search import RandomSearch
from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from core_entities.objectives import Objectives

# A NaN prediction fails every optimizer with an error naming the surrogate. Plus and minus infinity are ranked like any value.

SINGLE_OBJECTIVE_ALGORITHMS = ["gaco", "gwo", "bee_colony", "de", "sea", "sga", "sade", "de1220", "cmaes", "pso", "pso_gen"]
MULTI_OBJECTIVE_ALGORITHMS = ["moead", "nsga2", "maco", "moead_gen", "nspso"]
ALGORITHMS = SINGLE_OBJECTIVE_ALGORITHMS + MULTI_OBJECTIVE_ALGORITHMS
POPULATION_SIZE = {"nsga2": 72, "maco": 126}  # NSGA2 needs a multiple of 4; the products take 70 for the others
DEFAULT_POPULATION_SIZE = 70

SINGLE_OBJECTIVE_TEST_CASE = 13  # flat, one minimized objective, MOEA with its own transformers
MULTI_OBJECTIVE_TEST_CASE = 7    # flat, five objectives, NSGA2

MINUS_INFINITY, PLUS_INFINITY, NOT_A_NUMBER = "minus infinity", "plus infinity", "not a number"
INITIAL_POPULATION, CREATED_BY_THE_ALGORITHM = 1, 2  # the number of the batch of predictions with the first bad values


def _fitted_surrogate(get_experiment, test_case: int) -> Tuple[Surrogate, Dict]:
    """:return: the surrogate of the test case's first region, fitted on random data, and the test case's model."""
    description, search_space = get_experiment(test_case)
    objectives = Objectives.from_description(description["Context"]["TaskConfiguration"]["Objectives"])
    model = description["ConfigurationSelection"]["Predictor"]["Model"]
    region = search_space.regions[0]
    surrogate = SurrogateOrchestrator().get_surrogate(model["Surrogate"], region, objectives)

    rng = np.random.default_rng(0)
    features = pd.DataFrame({hp.name: [hp.transform(share) for share in rng.uniform(0, 1, 60)] for hp in region})
    assert surrogate.create(features, pd.DataFrame({name: rng.uniform(0, 1, 60) for name in objectives.names}))
    return surrogate, model


def _predicting_bad_values(monkeypatch, surrogate: Surrogate, optimizer: Optimizer, kind: str, first_batch: int):
    """From the `first_batch`-th batch on (MOEA's initial population is the first), every even row of each batch,
    counted from 0, gets a prediction that is not finite in the columns of the criteria the surrogate declares: minus
    infinity (the best possible value), plus infinity (the worst) or NaN."""
    predict_batch, batches = surrogate._predict_batch, []
    criteria = [criterion.name for criterion in surrogate.output_criteria()]
    # the optimizers minimize each criterion times its sign
    signs = np.array([criterion.sign for criterion in optimizer.resolve_criteria(surrogate)])
    bad_value = {MINUS_INFINITY: -np.inf * signs, PLUS_INFINITY: np.inf * signs, NOT_A_NUMBER: np.nan}[kind]

    def predict_batch_with_bad_values(configurations, *arguments, **keywords):
        batches.append(1)
        result = predict_batch(configurations, *arguments, **keywords)
        if len(batches) >= first_batch:
            result = result.copy()
            result.loc[result.index[::2], criteria] = bad_value
        return result

    monkeypatch.setattr(surrogate, "_predict_batch", predict_batch_with_bad_values)


class TestMOEA:

    @staticmethod
    def _surrogate_and_moea(get_experiment, algorithm: str) -> Tuple[Surrogate, Optimizer]:
        single_objective = algorithm in SINGLE_OBJECTIVE_ALGORITHMS
        test_case = SINGLE_OBJECTIVE_TEST_CASE if single_objective else MULTI_OBJECTIVE_TEST_CASE
        surrogate, model = _fitted_surrogate(get_experiment, test_case)
        optimizer = OptimizerOrchestrator().get_optimizer(model["Optimizer"], surrogate.region, surrogate.objectives)
        optimizer.algorithms, optimizer.generations = [algorithm], 2
        optimizer.pop_size = POPULATION_SIZE.get(algorithm, DEFAULT_POPULATION_SIZE)
        return surrogate, optimizer

    @pytest.mark.parametrize("first_batch", [INITIAL_POPULATION, CREATED_BY_THE_ALGORITHM])
    @pytest.mark.parametrize("algorithm", ALGORITHMS)
    def test_an_algorithm_stops_with_an_error_naming_the_surrogate_when_a_prediction_is_nan(
            self, get_experiment, monkeypatch, algorithm, first_batch):
        surrogate, optimizer = self._surrogate_and_moea(get_experiment, algorithm)
        _predicting_bad_values(monkeypatch, surrogate, optimizer, NOT_A_NUMBER, first_batch)

        with pytest.raises(ValueError, match=type(surrogate).__name__):
            optimizer.optimize(surrogate)

    @pytest.mark.parametrize("first_batch", [INITIAL_POPULATION, CREATED_BY_THE_ALGORITHM])
    @pytest.mark.parametrize("kind", [MINUS_INFINITY, PLUS_INFINITY])
    @pytest.mark.parametrize("algorithm", ALGORITHMS)
    def test_an_algorithm_proposes_candidates_when_a_prediction_is_infinite(
            self, get_experiment, monkeypatch, algorithm, kind, first_batch):
        surrogate, optimizer = self._surrogate_and_moea(get_experiment, algorithm)
        _predicting_bad_values(monkeypatch, surrogate, optimizer, kind, first_batch)

        candidates = optimizer.optimize(surrogate)

        assert len(candidates) > 0


class TestRandomSearch:

    @staticmethod
    def _surrogate_and_random_search(get_experiment) -> Tuple[Surrogate, RandomSearch]:
        surrogate, _ = _fitted_surrogate(get_experiment, SINGLE_OBJECTIVE_TEST_CASE)
        random_search = RandomSearch({"Instance": {"RandomSearch": {"SamplingSize": 60}}}, surrogate.region,
                                     surrogate.objectives)
        return surrogate, random_search

    def test_it_stops_with_an_error_naming_the_surrogate_when_a_prediction_is_nan(self, get_experiment, monkeypatch):
        surrogate, random_search = self._surrogate_and_random_search(get_experiment)
        _predicting_bad_values(monkeypatch, surrogate, random_search, NOT_A_NUMBER, first_batch=1)

        with pytest.raises(ValueError, match=type(surrogate).__name__):
            random_search.optimize(surrogate)

    @pytest.mark.parametrize("kind, position, value", [(MINUS_INFINITY, 0, -np.inf), (PLUS_INFINITY, -1, np.inf)])
    def test_it_ranks_minus_infinity_first_and_plus_infinity_last_for_a_minimized_objective(
            self, get_experiment, monkeypatch, kind, position, value):
        surrogate, random_search = self._surrogate_and_random_search(get_experiment)
        _predicting_bad_values(monkeypatch, surrogate, random_search, kind, first_batch=1)

        candidates = random_search.optimize(surrogate)

        assert candidates[next(iter(surrogate.objectives)).name].iloc[position] == value
