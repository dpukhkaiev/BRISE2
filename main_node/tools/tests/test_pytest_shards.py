from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

PLUGIN = ["-p", "tools.pytest_shards"]
MAIN_NODE = Path(__file__).resolve().parents[2]

TESTS_IN_FILE = 10
SHARD_COUNTS = [1, 2, 3, 4, 7, 10]


def collected(pytester, *args):
    """Collects (no test runs) in the pytester's directory with the plugin loaded, returns the ids of the tests left
    after pytest's own selection and the plugin's."""
    reprec = pytester.inline_run(*PLUGIN, "--collect-only", *args)
    assert reprec.ret == pytest.ExitCode.OK
    return [item.nodeid for item in reprec.getcall("pytest_collection_finish").session.items]


def shards(pytester, num_shards, *args):
    return [
        collected(pytester, *args, "--num-shards", str(num_shards), "--shard-id", str(shard_id))
        for shard_id in range(num_shards)
    ]


def collected_in_subprocess(pytester, *args):
    """Collects in a new Python process (a hash seed is set once per process), returns the ids in collection order."""
    result = pytester.runpytest_subprocess(*PLUGIN, "--collect-only", "-q", *args)
    assert result.ret == pytest.ExitCode.OK
    return [line for line in result.outlines if "::" in line]


@pytest.fixture
def seed_dependent_order(pytester):
    # the cases come from a set of strings: their order changes with PYTHONHASHSEED, as an unsorted glob's would
    # change with the file system
    pytester.makepyfile(
        test_seeded="""
import pytest

NAMES = list({"alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet"})

@pytest.mark.parametrize("name", NAMES)
def test_case(name): pass
"""
    )
    return pytester


@pytest.fixture
def ten_tests(pytester):
    pytester.makepyfile(
        test_ten="\n".join(f"def test_{i}(): pass" for i in range(TESTS_IN_FILE))
    )
    return pytester


@pytest.fixture
def two_parametrized_functions(pytester):
    pytester.makepyfile(
        test_params="""
import pytest

@pytest.mark.parametrize("product", range(10))
def test_slow(product): pass

@pytest.mark.parametrize("product", range(10))
def test_fast(product): pass
"""
    )
    return pytester


class TestPytestShards:
    # the plugin splits the collected tests between several runs: every run collects the same tests and
    # runs only its shard

    @pytest.mark.parametrize("num_shards", SHARD_COUNTS)
    def test_shards_together_hold_every_test_once(self, ten_tests, num_shards):
        everything = collected(ten_tests)
        in_shards = [test_id for shard in shards(ten_tests, num_shards) for test_id in shard]
        assert len(everything) == TESTS_IN_FILE
        assert sorted(in_shards) == sorted(everything)

    @pytest.mark.parametrize("num_shards", SHARD_COUNTS)
    def test_shards_differ_in_size_by_at_most_one(self, ten_tests, num_shards):
        sizes = [len(shard) for shard in shards(ten_tests, num_shards)]
        assert max(sizes) - min(sizes) <= 1

    def test_all_tests_are_collected_without_shard_options(self, ten_tests):
        assert len(collected(ten_tests)) == TESTS_IN_FILE

    def test_a_shard_holds_the_same_tests_whatever_the_collection_order(self, seed_dependent_order, monkeypatch):
        # every run collects in a process of its own, possibly on another machine, and a re-run starts another
        # one: the shards must agree even where the collection order differs between processes
        monkeypatch.setenv("PYTHONPATH", str(MAIN_NODE))
        unsharded, shard = [], []
        for seed in ("1", "2", "3"):
            monkeypatch.setenv("PYTHONHASHSEED", seed)
            unsharded.append(collected_in_subprocess(seed_dependent_order))
            shard.append(collected_in_subprocess(seed_dependent_order, "--num-shards", "3", "--shard-id", "1"))
        # the precondition: the order of the generated file does depend on the seed
        assert len({tuple(order) for order in unsharded}) > 1
        assert set(unsharded[0]) == set(unsharded[1]) == set(unsharded[2])
        assert len(shard[0]) == 3
        assert set(shard[0]) == set(shard[1]) == set(shard[2])

    def test_the_cases_of_each_function_are_spread_evenly_over_the_shards(self, two_parametrized_functions):
        # a function's cases are collected next to each other and one function can hold most of the run's time:
        # each shard must get its share of every function's cases, not a block of them
        in_shards = shards(two_parametrized_functions, 4)
        for function in ("test_slow", "test_fast"):
            cases = [len([test_id for test_id in shard if function in test_id]) for shard in in_shards]
            assert sum(cases) == 10
            assert max(cases) - min(cases) <= 1

    def test_shards_split_what_a_keyword_selects(self, ten_tests):
        # the split happens after -k: sharding the ten tests first would put all four selected tests in one shard
        keyword = ["-k", "test_0 or test_3 or test_6 or test_9"]
        selected = collected(ten_tests, *keyword)
        in_shards = shards(ten_tests, 3, *keyword)
        sizes = [len(shard) for shard in in_shards]
        assert len(selected) == 4
        assert sorted(test_id for shard in in_shards for test_id in shard) == sorted(selected)
        assert max(sizes) - min(sizes) <= 1

    def test_tests_of_other_shards_are_reported_as_deselected(self, ten_tests):
        result = ten_tests.runpytest(*PLUGIN, "--num-shards", "5", "--shard-id", "0")
        result.assert_outcomes(passed=2, deselected=8)

    @pytest.mark.parametrize(
        "options",
        [
            ["--num-shards", "3"],
            ["--shard-id", "0"],
            ["--num-shards", "3", "--shard-id", "3"],
            ["--num-shards", "3", "--shard-id", "-1"],
            ["--num-shards", "0", "--shard-id", "0"],
            ["--num-shards", "-2", "--shard-id", "0"],
        ],
        ids=["no_shard_id", "no_num_shards", "id_equals_count", "negative_id", "zero_shards", "negative_shards"],
    )
    def test_invalid_shard_options_are_a_usage_error(self, ten_tests, options):
        # a usage error ends the session before collection, so no test runs
        result = ten_tests.runpytest(*PLUGIN, *options)
        assert result.ret == pytest.ExitCode.USAGE_ERROR
