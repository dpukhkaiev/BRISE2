import copy
import pathlib
import pickle
from functools import partial
from itertools import combinations

import numpy as np
import pandas as pd
import pytest

from core_entities.search_space import (
    INACTIVE_CATEGORY, SEARCH_SPACE_PREFIX, FloatHyperparameter, IntegerHyperparameter, NominalHyperparameter,
    OrdinalHyperparameter
)
from tools.initial_config import load_experiment_setup

PRODUCT_CONFIGURATIONS = sorted(
    (pathlib.Path(__file__).resolve().parents[2] / "Resources/tests/test_cases_product_configurations").glob("*.json"))


def _numeric(hyperparameter_class, **changes):
    arguments = dict(name="p", level=1, lower=0, upper=10, default_value=5)
    arguments.update(changes)
    return hyperparameter_class(**arguments)


def _categorical(hyperparameter_class, **changes):
    arguments = dict(name="p", level=1, categories=["a", "b", "c"], default_value="b")
    arguments.update(changes)
    return hyperparameter_class(**arguments)


def _child(name, parent, activation_category):
    return IntegerHyperparameter(name, 2, 0, 10, 5, parent=parent, activation_category=activation_category)


BUILDERS = {
    "integer": partial(_numeric, IntegerHyperparameter),
    "float": partial(_numeric, FloatHyperparameter),
    "nominal": partial(_categorical, NominalHyperparameter),
    "ordinal": partial(_categorical, OrdinalHyperparameter),
}
NUMERIC_CHANGES = [("name", "q"), ("level", 2), ("lower", 1), ("upper", 11), ("default_value", 6)]
CATEGORICAL_CHANGES = [("name", "q"), ("level", 2), ("categories", ["a", "b", "c", "d"]),
                       ("categories", ["a", "b", "d"]), ("default_value", "c")]
CHANGED_FIELDS = (
    [(kind, field, value) for kind in ("integer", "float") for field, value in NUMERIC_CHANGES]
    + [(kind, field, value) for kind in ("nominal", "ordinal") for field, value in CATEGORICAL_CHANGES])


def _built_anew(hyperparameter, build):
    return build()


def _deep_copy(hyperparameter, build):
    return copy.deepcopy(hyperparameter)


def _pickled_copy(hyperparameter, build):
    return pickle.loads(pickle.dumps(hyperparameter))


class TestEqualWidthBins:
    """
    Sampling maps a value of [0, 1] to a category or an integer, so each of them must get an equal share of it.
    """

    @staticmethod
    def _counts(hyperparameter, resolution=10000):
        values = [hyperparameter.transform(v) for v in np.linspace(0, 1, resolution)]
        return pd.Series(values).value_counts(normalize=True).sort_index()

    def test_every_category_gets_an_equal_share(self):
        shares = self._counts(NominalHyperparameter("n", 0, list("abcde")))

        assert list(shares.index) == list("abcde")
        assert np.allclose(shares.values, 0.2, atol=0.01)

    def test_every_integer_gets_an_equal_share(self):
        shares = self._counts(IntegerHyperparameter("i", 0, 1, 10))

        assert list(shares.index) == list(range(1, 11))
        assert np.allclose(shares.values, 0.1, atol=0.01)

    def test_the_ends_of_the_range_map_to_the_bounds(self):
        integer = IntegerHyperparameter("i", 0, 3, 7, default_value=5)
        nominal = NominalHyperparameter("n", 0, ["x", "y", "z"])

        assert (integer.transform(0), integer.transform(1)) == (3, 7)
        assert (nominal.transform(0), nominal.transform(1)) == ("x", "z")


class TestDefaultValues:

    def test_declared_zero_default_is_kept(self):
        assert IntegerHyperparameter("i", 0, 0, 10, default_value=0).get_default()["i"] == 0
        assert NominalHyperparameter("n", 0, [0, 1, 2], default_value=0).get_default()["n"] == 0
        assert FloatHyperparameter("f", 0, 0.0, 1.0, default_value=0.0).get_default()["f"] == 0.0

    def test_missing_default_is_the_middle_of_the_bounds(self):
        assert IntegerHyperparameter("i", 0, 3, 7).get_default()["i"] == 5
        assert FloatHyperparameter("f", 0, 2.0, 4.0).get_default()["f"] == 3.0
        assert NominalHyperparameter("n", 0, ["x", "y", "z"]).get_default()["n"] == "y"


class TestInactiveValue:
    """
    A configuration holds only its active parameters. A parameter that is missing from it is represented by its
    inactive value: below the lower bound of a numeric parameter, a value that is none of the categories of a
    categorical one. The value is defined here only, and never stored in a configuration.
    """

    @pytest.mark.parametrize("hyperparameter_class", [NominalHyperparameter, OrdinalHyperparameter])
    def test_categorical_parameter_has_an_inactive_value_that_is_not_one_of_its_categories(self, hyperparameter_class):
        categories = [f"{SEARCH_SPACE_PREFIX}.N0.{name}" for name in ("A", "B", "C")]
        hyperparameter = hyperparameter_class(f"{SEARCH_SPACE_PREFIX}.N0", 0, categories)

        assert hyperparameter.inactive_value() not in hyperparameter.categories
        assert not hyperparameter.inactive_value().startswith(SEARCH_SPACE_PREFIX)

    def test_category_equal_to_the_inactive_value_is_rejected(self):
        nominal = NominalHyperparameter("n", 0, ["a", INACTIVE_CATEGORY])

        with pytest.raises(ValueError):
            nominal.inactive_value()

    @pytest.mark.parametrize("hyperparameter", [IntegerHyperparameter("i", 0, 3, 7), FloatHyperparameter("f", 0, 2.5, 4.5)])
    def test_numeric_parameter_gets_a_value_one_range_below_its_lower_bound(self, hyperparameter):
        # min-max scaling over the bounds therefore maps it to -1 (for a non-empty range)
        lower, upper = hyperparameter.get_lower(), hyperparameter.get_upper()

        assert hyperparameter.inactive_value() == lower - (upper - lower)
        assert type(hyperparameter.inactive_value()) is type(lower)

    def test_numeric_parameter_with_equal_bounds_gets_a_value_outside_them(self):
        assert IntegerHyperparameter("i", 0, 5, 5).inactive_value() < 5
        assert FloatHyperparameter("f", 0, 2.0, 2.0).inactive_value() < 2.0


class TestHyperparameterEquality:
    """
    Hyperparameters of every type compare by value: the class, the name, the level and what the type adds (the bounds and
    the default of a numeric one; the categories and the default of a categorical one, as a set for a nominal one and in
    order for an ordinal one). Equal hyperparameters hash equally. Children and parent do not count.
    """

    @pytest.mark.parametrize("make_copy", [_built_anew, _deep_copy, _pickled_copy])
    @pytest.mark.parametrize("kind", BUILDERS)
    def test_a_copy_equals_its_original_and_hashes_equally(self, kind, make_copy):
        original = BUILDERS[kind]()

        duplicate = make_copy(original, BUILDERS[kind])

        assert duplicate == original
        assert hash(duplicate) == hash(original)
        assert len({original, duplicate}) == 1

    @pytest.mark.parametrize("kind, field, value", CHANGED_FIELDS)
    def test_a_changed_field_makes_the_hyperparameters_unequal(self, kind, field, value):
        build = BUILDERS[kind]

        assert build(**{field: value}) != build()

    @pytest.mark.parametrize("first_kind, second_kind", list(combinations(BUILDERS, 2)))
    def test_hyperparameters_of_different_types_with_one_name_are_unequal_both_ways(self, first_kind, second_kind):
        first, second = BUILDERS[first_kind](), BUILDERS[second_kind]()

        assert first != second
        assert second != first

    def test_nominal_categories_in_another_order_are_equal_and_hash_equally(self):
        original = BUILDERS["nominal"]()
        reordered = BUILDERS["nominal"](categories=["c", "a", "b"])

        assert reordered == original
        assert hash(reordered) == hash(original)

    def test_ordinal_categories_in_another_order_are_unequal(self):
        assert BUILDERS["ordinal"](categories=["c", "a", "b"]) != BUILDERS["ordinal"]()

    @pytest.mark.parametrize("kind", ["nominal", "ordinal"])
    def test_children_do_not_count(self, kind):
        with_child = BUILDERS[kind]()
        with_child.add_child_hyperparameter(
            IntegerHyperparameter("c", 2, 0, 10, 5, parent=with_child, activation_category="a"), "a")

        assert with_child == BUILDERS[kind]()

    def test_the_parent_does_not_count(self):
        first_parent, second_parent = BUILDERS["nominal"](name="x"), BUILDERS["nominal"](name="y")
        first = IntegerHyperparameter("c", 2, 0, 10, 5, parent=first_parent, activation_category="a")
        second = IntegerHyperparameter("c", 2, 0, 10, 5, parent=second_parent, activation_category="a")

        assert first == second

    def test_a_parameter_of_the_flat_view_equals_the_one_of_the_hierarchical_view(self, get_experiment):
        _, search_space = get_experiment(15)

        flat = {hp.name: hp for hp in search_space.flat_view.get_children()}
        hierarchical = {hp.name: hp for hp in search_space.flatten(search_space.hierarchical_view)}

        assert flat.keys() == hierarchical.keys()
        assert all(flat[name] == hierarchical[name] for name in flat)

    @pytest.mark.parametrize("kind", BUILDERS)
    def test_a_comparison_with_another_object_gives_false_without_raising(self, kind):
        hyperparameter = BUILDERS[kind]()

        assert (hyperparameter == None) is False  # noqa: E711
        assert (hyperparameter != None) is True  # noqa: E711
        assert (hyperparameter == "p") is False
        assert (hyperparameter in ["p", "q"]) is False

    @pytest.mark.parametrize("path", PRODUCT_CONFIGURATIONS, ids=lambda path: path.name)
    def test_every_region_equals_its_pickled_copy_and_finds_its_entry(self, path):
        _, search_space = load_experiment_setup(str(path))
        entries = {region: index for index, region in enumerate(search_space.regions)}

        pickled_regions = pickle.loads(pickle.dumps(search_space)).regions

        assert pickled_regions == search_space.regions
        assert [entries.get(region) for region in pickled_regions] == list(range(len(pickled_regions)))


class TestSiblings:
    """
    Hyperparameters are siblings when they share one parent and one activation category; a region is made of them.
    """

    def test_children_of_one_parent_and_one_activation_category_are_siblings(self):
        parent = BUILDERS["nominal"]()
        first, second = _child("c1", parent, "a"), _child("c2", parent, "a")

        assert first.is_sibling_of(second)
        assert second.is_sibling_of(first)

    def test_a_hyperparameter_is_its_own_sibling(self):
        child = _child("c1", BUILDERS["nominal"](), "a")

        assert child.is_sibling_of(child)

    def test_children_of_one_parent_under_different_activation_categories_are_not_siblings(self):
        parent = BUILDERS["nominal"]()
        first, second = _child("c1", parent, "a"), _child("c2", parent, "b")

        assert not first.is_sibling_of(second)
        assert not second.is_sibling_of(first)
