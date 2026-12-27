import pandas as pd
import pytest

from configuration_selection.model.value_transformer.normalized_weighted_sum import NormalizedWeightedSum
from configuration_selection.model.value_transformer.tpe_ei import TpeEi
from configuration_selection.model.value_transformer.weighted_sum import WeightedSum
from core_entities.objectives import Criterion, Objectives

WEIGHTS = [1, 2]
# the directions of two objectives: both minimized, one of each, both maximized
DIRECTIONS_OF_TWO_OBJECTIVES = [(True, True), (True, False), (False, False)]
# each scalarizer with the Type it is selected by, which also names the value it derives
SCALARIZERS = [
    pytest.param(WeightedSum, "weighted_sum", id="weighted_sum"),
    pytest.param(NormalizedWeightedSum, "normalized_weighted_sum", id="normalized_weighted_sum"),
]


def _objectives(*minimizations) -> Objectives:
    return Objectives.from_description({
        f"Y{i + 1}": {"Name": f"Y{i + 1}", "DataType": "float", "Minimization": m,
                      "MinExpectedValue": 0, "MaxExpectedValue": 10} for i, m in enumerate(minimizations)})


def _scalarizer(scalarizer_class, type_name: str, objectives: Objectives):
    return scalarizer_class({scalarizer_class.__name__: {"Type": type_name, "Weights": WEIGHTS}}, objectives)


def _weighted_sum(objectives: Objectives) -> WeightedSum:
    return _scalarizer(WeightedSum, "weighted_sum", objectives)


def _directions(criteria) -> list:
    return [(criterion.name, criterion.minimization) for criterion in criteria]


class TestWeightedSum:

    @pytest.mark.parametrize("minimizations, expected", [
        ((True, True), [12.0, 3.0]),  # the objectives are summed as they are
        ((True, False), [-8.0, -1.0]),  # a maximized objective is subtracted: Y1 - 2 * Y2
        ((False, True), [8.0, 1.0]),  # -Y1 + 2 * Y2
        ((False, False), [-12.0, -3.0]),  # the weighted sum of two maximized objectives is negated: Y is minimized
    ])
    def test_a_maximized_objective_is_weighted_by_its_negation(self, minimizations, expected):
        objectives = _objectives(*minimizations)
        predictions = pd.DataFrame({"Y1": [2.0, 1.0], "Y2": [5.0, 1.0]})

        transformed = _weighted_sum(objectives).transform(predictions, tuple(objectives))

        assert transformed["weighted_sum(Y1,Y2)"].tolist() == pytest.approx(expected)

    @pytest.mark.parametrize("minimizations", DIRECTIONS_OF_TWO_OBJECTIVES)
    def test_a_maximized_criterion_is_weighted_by_its_negation_whatever_the_direction_of_its_objective(
            self, minimizations):
        objectives = _objectives(*minimizations)
        # a bound to maximize per objective, as a multi-armed bandit declares its upper confidence bound
        incoming = tuple(Criterion.derived("ucb", [objective], minimization=False) for objective in objectives)
        values = pd.DataFrame({incoming[0].name: [2.0, 1.0], incoming[1].name: [5.0, 1.0]})

        transformed = _weighted_sum(objectives).transform(values, incoming)

        assert transformed.iloc[:, 0].tolist() == pytest.approx([-12.0, -3.0])  # -(2 + 2 * 5), -(1 + 2 * 1): minimized

    @pytest.mark.parametrize("minimizations", DIRECTIONS_OF_TWO_OBJECTIVES)
    def test_the_weighted_sum_is_declared_minimized_whatever_the_directions_of_the_objectives(self, minimizations):
        objectives = _objectives(*minimizations)

        criteria = _weighted_sum(objectives).transform_criteria(tuple(objectives))

        assert _directions(criteria) == [("weighted_sum(Y1,Y2)", True)]


class TestTpeEi:

    @pytest.mark.parametrize("minimization", [True, False])
    def test_the_ratio_is_declared_maximized_whatever_the_direction_of_the_objective(self, minimization):
        objectives = _objectives(minimization)
        acquisition_function = TpeEi({"TPE_EI": {"Type": "tpe_ei"}}, objectives)

        criteria = acquisition_function.transform_criteria(None)  # a TPE declares no rankable value of its own

        assert _directions(criteria) == [("ratio(Y1)", False)]


@pytest.mark.parametrize("scalarizer_class, type_name", SCALARIZERS)
def test_a_scalarizer_names_its_column_as_it_declares_it_for_the_criteria_that_come_in(scalarizer_class, type_name):
    objectives = _objectives(True, False)
    # f(Y1) and f(Y2): values derived from the objectives, as a surrogate declares them when it does not predict the
    # objectives
    incoming = tuple(Criterion.derived("f", [objective], objective.minimization) for objective in objectives)
    scalarizer = _scalarizer(scalarizer_class, type_name, objectives)
    values = pd.DataFrame({criterion.name: [2.0, 5.0] for criterion in incoming})

    transformed = scalarizer.transform(values, incoming)

    declared = [criterion.name for criterion in scalarizer.transform_criteria(incoming)]
    assert list(transformed.columns) == declared
    assert declared == [Criterion.derived(type_name, incoming, minimization=True).name]


@pytest.mark.parametrize("scalarizer_class, type_name", SCALARIZERS)
def test_a_scalarizer_given_columns_without_criteria_fails_naming_itself(scalarizer_class, type_name):
    scalarizer = _scalarizer(scalarizer_class, type_name, _objectives(True, False))

    with pytest.raises(ValueError, match=rf"\b{scalarizer_class.__name__}\b"):
        # None: the values hold no criteria
        scalarizer.transform(pd.DataFrame({"Y1": [2.0], "Y2": [5.0]}), None)
