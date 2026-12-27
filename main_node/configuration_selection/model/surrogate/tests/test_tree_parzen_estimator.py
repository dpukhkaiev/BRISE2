import itertools

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from configuration_selection.model.surrogate.tree_parzen_estimator import TreeParzenEstimator
from configuration_selection.model.value_transformer.tpe_ei import TpeEi
from core_entities.objectives import Objectives
from core_entities.search_space import FloatHyperparameter, NominalHyperparameter, OrdinalHyperparameter, active_mask, \
    find_parameters_activated_within_region

# The estimator splits the measured configurations into a good and a bad group and estimates a density for each. A
# group that has not measured every category of a categorical parameter must still give the unmeasured category a
# density: a finite, positive one, no more than a measured category's. Whatever a group holds, the densities of all the
# categories of a nominal parameter add up to the density without that parameter: this is how the tests tell a right
# count of the categories from a wrong one. Every discrete kernel stays in its range, whatever the bandwidth the data or
# the product asks for, and every column gets the kernel of its own parameter's type.

REGION = (FloatHyperparameter("speed", 0, 0.0, 10.0),
          NominalHyperparameter("kind", 0, ["a", "b", "c"]),
          OrdinalHyperparameter("level", 0, ["low", "mid", "high"]))
OBJECTIVES = Objectives.from_description({"Y1": {"Name": "Y1", "DataType": "float", "Minimization": True,
                                                  "MinExpectedValue": 0, "MaxExpectedValue": float("inf")}})
TRANSFORMERS = {
    "FloatTransformer": {"SklearnFloatMinMaxScaler": {"Type": "sklearn_float_transformer"}},
    "NominalTransformer": {"SklearnBinaryEncoder": {"Type": "sklearn_binary_transformer"}},
    "OrdinalTransformer": {"SklearnOrdinalEncoder": {"Type": "sklearn_ordinal_transformer"}},
}
FLOOR = 1e-32  # the TPE's lowest density
EQUAL = 1 + 1e-9  # a flat kernel gives equal densities, up to rounding

# The values of the nominal column `kind` of 10 configurations, the label is the row number. The good group is the best
# ones, the lowest labels, as Y1 is minimized: it takes at least one more than the number of parameters, so rows 0-3, and
# the bad group rows 4-9. Both groups hold every category of the ordinal column `level`.
NOMINAL_KINDS = {
    "the good group holds one of three": ["a", "a", "a", "a", "a", "b", "c", "a", "b", "c"],
    "the good group holds two of three": ["a", "b", "a", "b", "a", "b", "c", "a", "b", "c"],
    "the good group holds the first and the last of three": ["a", "c", "a", "c", "b", "b", "a", "b", "c", "b"],
    "the bad group holds one of three": ["a", "b", "c", "a", "a", "a", "a", "a", "a", "a"],
    "the bad group holds two of three": ["a", "b", "c", "a", "a", "b", "a", "b", "a", "b"],
    "both groups hold all": ["a", "b", "c", "a", "a", "b", "c", "a", "b", "c"],
}
NOMINAL_MISSING_A_CATEGORY = [name for name in NOMINAL_KINDS if name != "both groups hold all"]
NOMINAL_FIRST_AND_LAST = "the good group holds the first and the last of three"  # their codes are two apart
# the good group holds a three times and b once, never c; the bad group holds b and c, never a
NOMINAL_MOSTLY_TWO = ["a", "a", "a", "b", "c", "b", "c", "b", "c", "b"]


def _description(transformers, min_bandwidth=0.1):
    return {
        "ConfigurationTransformers": transformers,
        "Instance": {"TreeParzenEstimator": {"MultiObjective": False, "Parameters": {
            "top_n_percent": 30, "random_fraction": 0.0, "bandwidth_factor": 3, "min_bandwidth": min_bandwidth}}},
    }


def _built(region, transformers, features, min_bandwidth=0.1) -> TreeParzenEstimator:
    """An estimator built on the features, the label of a configuration is its row number."""
    surrogate = TreeParzenEstimator(_description(transformers, min_bandwidth), region, OBJECTIVES)
    assert surrogate.create(features, pd.DataFrame({"Y1": np.arange(len(features), dtype=float)}))
    return surrogate


def _estimator(kinds, min_bandwidth=0.1) -> TreeParzenEstimator:
    features = pd.DataFrame({"speed": np.arange(10, dtype=float), "kind": kinds,
                             "level": ["low", "mid", "high"] * 3 + ["low"]})
    return _built(REGION, TRANSFORMERS, features, min_bandwidth)


def _candidates() -> pd.DataFrame:
    # candidates 0-2 and 3-5: the same speed and level, every kind
    return pd.DataFrame({"speed": [4.5] * 3 + [8.0] * 3, "kind": ["a", "b", "c"] * 2, "level": ["mid"] * 3 + ["high"] * 3})


def _without_the_column(fitted, column=None):
    """The density statsmodels estimates from the data of a group without one column (by default its unordered one), with
    the bandwidths of the others."""
    if column is None:
        column = fitted.var_type.index("u")
    others = [i for i in range(len(fitted.var_type)) if i != column]
    reference = sm.nonparametric.KDEMultivariate(data=fitted.data[:, others], var_type="".join(fitted.var_type[i] for i in others),
                                                 bw=fitted.bw[others])
    return others, reference


@pytest.mark.parametrize("predicted", ["in a batch", "alone"])  # MOEA predicts a whole population or one individual
@pytest.mark.parametrize("scenario", NOMINAL_MISSING_A_CATEGORY)
def test_a_category_that_a_group_has_not_measured_gets_a_finite_density(scenario, predicted):
    estimator = _estimator(NOMINAL_KINDS[scenario])

    if predicted == "in a batch":
        densities = estimator.predict_batch(_candidates())
    else:
        densities = pd.concat([estimator.predict(candidate) for _, candidate in _candidates().iterrows()], ignore_index=True)

    assert np.isfinite(densities.to_numpy()).all() and (densities.to_numpy() > FLOOR).all()


@pytest.mark.parametrize("group", ["good", "bad"])
def test_the_categories_that_a_group_has_not_measured_score_below_the_one_it_has(group):
    densities = _estimator(NOMINAL_KINDS[f"the {group} group holds one of three"]).predict_batch(_candidates())
    densities = densities[f"Y1_probability_{group}"].to_numpy()

    # candidates 0-2 and 3-5 are the kinds a, b, c; the group holds a
    assert (densities[[1, 2, 4, 5]] < densities[[0, 0, 3, 3]]).all()


def test_the_acquisition_function_scores_every_candidate_when_the_good_group_has_not_measured_a_category():
    acquisition_function = TpeEi({"TPE_EI": {"Type": "tpe_ei"}}, OBJECTIVES)

    densities = _estimator(NOMINAL_KINDS["the good group holds one of three"]).predict_batch(_candidates())
    scores = acquisition_function.transform(densities, None)  # a TPE declares no criteria

    assert np.isfinite(scores.to_numpy()).all()


@pytest.mark.parametrize("group", ["good", "bad"])
@pytest.mark.parametrize("scenario", NOMINAL_KINDS)
def test_the_densities_of_all_categories_add_up_to_the_density_without_the_parameter(scenario, group):
    estimator = _estimator(NOMINAL_KINDS[scenario])
    others, reference = _without_the_column(estimator.model[group])
    transformed = estimator._transform_configuration(_candidates())

    densities = estimator.predict_batch(_candidates())[f"Y1_probability_{group}"].to_numpy()

    for first in (0, 3):
        expected = reference.pdf(transformed.iloc[[first], others].to_numpy())
        np.testing.assert_allclose(densities[first:first + 3].sum(), expected)


@pytest.mark.parametrize("group", ["good", "bad"])
def test_the_density_equals_the_one_of_statsmodels_when_the_group_has_measured_every_category(group):
    estimator = _estimator(NOMINAL_KINDS["both groups hold all"])
    candidates = _candidates()
    fitted = estimator.model[group]
    reference = sm.nonparametric.KDEMultivariate(data=fitted.data, var_type=fitted.var_type, bw=fitted.bw)

    densities = estimator.predict_batch(candidates)[f"Y1_probability_{group}"]

    expected = np.maximum(reference.pdf(estimator._transform_configuration(candidates)), FLOOR)
    np.testing.assert_allclose(densities.to_numpy(), expected)


def test_an_unmeasured_category_gets_no_more_density_than_the_measured_ones_when_their_codes_are_far_apart():
    densities = _estimator(NOMINAL_KINDS[NOMINAL_FIRST_AND_LAST]).predict_batch(_candidates())["Y1_probability_good"].to_numpy()

    # candidates 0-2 and 3-5 are the kinds a, b, c; the good group holds a and c
    assert (densities[[1, 4]] <= np.minimum(densities[[0, 3]], densities[[2, 5]]) * EQUAL).all()


@pytest.mark.parametrize("min_bandwidth", [0.1, 50.0])  # the second is far above what the ordinal kernel allows
@pytest.mark.parametrize("group, levels", [
    ("good", ["l0", "l4", "l0", "l1", "l2", "l3", "l1", "l2", "l3", "l2"]),
    ("bad", ["l1", "l2", "l3", "l0", "l4", "l0", "l4", "l0", "l4", "l0"]),
])
def test_every_level_of_an_ordinal_parameter_gets_a_positive_density_when_a_group_holds_only_its_ends(group, levels, min_bandwidth):
    # the good group is the first three rows, the bad group the other seven: `levels` gives one of them only the first and the last
    region = (FloatHyperparameter("speed", 0, 0.0, 10.0), OrdinalHyperparameter("level", 0, ["l0", "l1", "l2", "l3", "l4"]))
    transformers = {key: TRANSFORMERS[key] for key in ("FloatTransformer", "OrdinalTransformer")}
    features = pd.DataFrame({"speed": np.arange(10, dtype=float), "level": levels})
    estimator = _built(region, transformers, features, min_bandwidth)
    candidates = pd.DataFrame({"speed": [2.0] * 5, "level": ["l0", "l1", "l2", "l3", "l4"]})

    densities = estimator.predict_batch(candidates)[f"Y1_probability_{group}"].to_numpy()

    assert (densities > FLOOR).all()  # a density at the floor is a kernel that left its range


@pytest.mark.parametrize("group, measured, unmeasured", [
    ("good", [0, 1, 3, 4], [2, 2, 5, 5]),  # the good group holds a and b
    ("bad", [1, 2, 4, 5], [0, 0, 3, 3]),  # the bad group holds b and c
])
def test_the_densities_stay_valid_when_min_bandwidth_is_far_above_what_a_discrete_kernel_allows(group, measured, unmeasured):
    densities = _estimator(NOMINAL_MOSTLY_TWO, min_bandwidth=50.0).predict_batch(_candidates())[f"Y1_probability_{group}"].to_numpy()

    assert np.isfinite(densities).all() and (densities > FLOOR).all()
    assert (densities[measured] >= densities[unmeasured] / EQUAL).all()


@pytest.mark.parametrize("group", ["good", "bad"])
def test_a_parameter_whose_name_contains_another_gets_the_kernel_of_its_own_type(group):
    # the name of the nominal x1 is part of the name of the float x10, and x1 comes first in the region
    region = (NominalHyperparameter("x1", 0, ["a", "b", "c"]), FloatHyperparameter("x10", 0, 0.0, 10.0))
    transformers = {key: TRANSFORMERS[key] for key in ("FloatTransformer", "NominalTransformer")}
    features = pd.DataFrame({"x1": ["a", "b", "c"] * 3 + ["a"], "x10": np.arange(10, dtype=float)})
    estimator = _built(region, transformers, features)  # both groups hold every category
    candidates = pd.DataFrame({"x1": ["a", "b", "c"], "x10": [2.5, 4.5, 7.0]})
    fitted = estimator.model[group]
    reference = sm.nonparametric.KDEMultivariate(data=fitted.data, var_type="uc", bw=fitted.bw)  # the columns: x1, x10

    densities = estimator.predict_batch(candidates)[f"Y1_probability_{group}"].to_numpy()

    expected = np.maximum(reference.pdf(estimator._transform_configuration(candidates)), FLOOR)
    np.testing.assert_allclose(densities, expected)


class TestAParameterThatCanBeInactive:
    """
    'test_case_13' is flat, has the branches N01 {F1, N1} and N02 {I1, O1}. N1 is inactive in the branch N02, and the
    surrogate's transformers encode its inactive value as one more category, so N1 has three values: its two and the
    inactive one. A transformer encodes a nominal parameter as one column of codes (3 levels here) or as one column per
    bit (2 levels each), and the levels of a column are the values it can take, not the ones a group has seen.
    """
    N0, N1 = "Context.SearchSpace.N0", "Context.SearchSpace.N0.N01.N1"
    CODES = {"NominalTransformer": {"SklearnBinaryEncoder": {"Type": "sklearn_binary_transformer"}}}
    LEVELS = {"one column of codes": [3], "one column per bit": [2, 2]}

    @pytest.fixture(params=["one column of codes", "one column per bit"])
    def setup(self, request, get_experiment):
        description, search_space = get_experiment(13)
        model = description["ConfigurationSelection"]["Predictor"]["Model"]
        objectives = Objectives.from_description(description["Context"]["TaskConfiguration"]["Objectives"])
        region = search_space.regions[0]
        transformers = dict(model["Surrogate"]["ConfigurationTransformers"])
        if request.param == "one column of codes":
            transformers.update(self.CODES)
        estimator = TreeParzenEstimator(_description(transformers), region, objectives)

        # N0 alternates between its branches, the branch N01 has the lower labels: the good group has only N01 rows, so
        # it has never seen the inactive value of N1 (N1 is inactive in the branch N02)
        rng = np.random.default_rng(0)
        features = pd.DataFrame({hp.name: [hp.transform(share) for share in rng.uniform(0, 1, 60)] for hp in region})
        branches = [hp for hp in region if hp.name == self.N0][0].categories
        features[self.N0] = [branches[i % 2] for i in range(60)]
        conditional = find_parameters_activated_within_region(region)
        mask = active_mask(features, [hp.activation_condition for hp in conditional])
        for hp in conditional:
            features.loc[~mask[hp.name], hp.name] = np.nan
        labels = pd.DataFrame({"Y1": rng.uniform(0, 1, 60) + (np.arange(60) % 2) * 10})
        assert estimator.create(features, labels)
        return estimator, features, self.LEVELS[request.param]

    @pytest.mark.parametrize("group", ["good", "bad"])
    def test_the_densities_of_every_value_of_its_columns_add_up_to_the_density_without_them(self, setup, group):
        estimator, features, levels = setup
        transformed = estimator._transform_configuration(features.iloc[[0]])
        columns = [i for i, name in enumerate(transformed.columns) if name.startswith(self.N1)]
        assert len(columns) == len(levels)
        fitted = estimator.model[group]
        others = [i for i in range(len(fitted.var_type)) if i not in columns]
        reference = sm.nonparametric.KDEMultivariate(data=fitted.data[:, others], var_type="".join(fitted.var_type[i] for i in others),
                                                     bw=fitted.bw[others])
        values = list(itertools.product(*[range(level) for level in levels]))
        every_value = pd.concat([transformed] * len(values), ignore_index=True)
        for row, value in enumerate(values):
            every_value.iloc[row, columns] = value

        densities = estimator.predict_batch(every_value, transform=False)[f"Y1_probability_{group}"].to_numpy()

        # the reference counts the levels of N0 in the data, and the good group holds one of its two: statsmodels divides
        # by zero, but evaluated at the value the group holds the density is right
        with np.errstate(divide="ignore"):
            expected = reference.pdf(transformed.iloc[[0], others].to_numpy())
        np.testing.assert_allclose(densities.sum(), expected)
