import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import r2_score

from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter
from configuration_selection.model.surrogate.composite_surrogate import CompositeSurrogate
from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from configuration_selection.model.validator.quality_validator import QualityValidator

X = FloatHyperparameter("x", 0, 0.0, 10.0)
OBJECTIVES = Objectives.from_description({
    name: {"Name": name, "DataType": "float", "Minimization": True, "MinExpectedValue": 0, "MaxExpectedValue": float("inf")}
    for name in ("Y1", "Y2")})
WEIGHTS = [2, 1]  # the weighted objective stays strongly dependent on x; with [1, 2] the slopes nearly cancel
FLOAT_TRANSFORMER = {"FloatTransformer": {"SklearnFloatMinMaxScaler": {"Type": "sklearn_float_transformer"}}}
# a surrogate without standard deviations, and one whose prediction holds a standard deviation next to each mean
SURROGATES = {
    "linear_regression": {"LinearRegression": {
        "MultiObjective": False, "Type": "sklearn_model_wrapper", "Class": "sklearn.linear_model.LinearRegression"}},
    "gaussian_process": {"GaussianProcessRegressor": {
        "MultiObjective": True, "Parameters": {"n_restarts_optimizer": 0}, "Type": "sklearn_gaussian_process",
        "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}},
}


def _surrogate(objectives, instance, value_transformers=None) -> Surrogate:
    description = {"ConfigurationTransformers": FLOAT_TRANSFORMER, "Instance": instance}
    if value_transformers:
        description["ValueTransformers"] = value_transformers
    return SurrogateOrchestrator().get_surrogate(description, (X,), objectives)


def _validator(surrogate, threshold=0.5) -> QualityValidator:
    description = {"Split": {"HoldOut": {"TrainingSet": 0.7}}, "QualityThreshold": threshold, "Type": "quality_validator"}
    return QualityValidator(description, (X,), surrogate.objectives)


def _data(n=40):
    """Two noisy linear objectives of x, so that a linear model fits them well but not perfectly."""
    rng = np.random.default_rng(0)
    x = np.linspace(0, 10, n)
    return pd.DataFrame({"x": x}), pd.DataFrame({"Y1": 3.0 * x + 1.0 + rng.normal(0, 1.5, n),
                                                  "Y2": -2.0 * x + 5.0 + rng.normal(0, 1.5, n)})


def _trained(objectives, instance, value_transformers=None) -> Surrogate:
    surrogate = _surrogate(Objectives(tuple(OBJECTIVES.by_name(name) for name in objectives)), instance,
                           value_transformers)
    features, labels = _data()
    assert surrogate.create(features.iloc[::2], labels[list(objectives)].iloc[::2])
    return surrogate


def _test_rows(objectives):
    features, labels = _data()
    return features.iloc[1::2], labels[list(objectives)].iloc[1::2]


def _predicted_row_by_row(surrogate, features) -> np.ndarray:
    """The predictions of the declared criteria, one configuration at a time."""
    criteria = [criterion.name for criterion in surrogate.output_criteria()]
    return np.vstack([surrogate.predict(row)[criteria].values for _, row in features.iterrows()])


class TestQualityValidation:

    @pytest.mark.parametrize("instance", SURROGATES.values(), ids=SURROGATES.keys())
    def test_the_score_of_a_scalarized_surrogate_compares_the_scalarized_labels(self, instance):
        value_transformers = {"ValueScalarizator": {"WeightedSum": {"Weights": WEIGHTS, "Type": "weighted_sum"}}}
        surrogate = _trained(["Y1", "Y2"], instance, value_transformers)
        features, labels = _test_rows(["Y1", "Y2"])
        expected = r2_score(labels.values @ np.array(WEIGHTS), _predicted_row_by_row(surrogate, features))

        is_valid, score = _validator(surrogate).validate(surrogate, features, labels)

        assert is_valid
        assert score == pytest.approx(expected)

    @pytest.mark.parametrize("instance", SURROGATES.values(), ids=SURROGATES.keys())
    def test_the_score_of_a_composite_surrogate_compares_each_objective_with_its_own_surrogate(self, instance):
        # the outer validation scores the composite of one surrogate per objective
        surrogate = CompositeSurrogate((_trained(["Y1"], instance), _trained(["Y2"], instance)), (X,))
        features, labels = _test_rows(["Y1", "Y2"])
        expected = r2_score(labels.values, _predicted_row_by_row(surrogate, features))

        is_valid, score = _validator(surrogate).validate(surrogate, features, labels)

        assert is_valid
        assert score == pytest.approx(expected)

    def test_a_score_below_the_threshold_is_not_valid(self):
        surrogate = _trained(["Y1"], SURROGATES["linear_regression"])
        features, labels = _test_rows(["Y1"])

        assert _validator(surrogate, threshold=0.9999).validate(surrogate, features, labels) == (False, float("-inf"))

    def test_two_configurations_are_too_few_to_validate(self):
        surrogate = _trained(["Y1"], SURROGATES["linear_regression"])
        features, labels = _test_rows(["Y1"])

        assert _validator(surrogate).validate(surrogate, features.iloc[:2], labels.iloc[:2]) == (False, float("-inf"))
