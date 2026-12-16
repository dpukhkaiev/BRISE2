import json
from pathlib import Path
from typing import List

import pytest

from configuration_distribution.configuration_distribution_orchestrator import ConfigurationDistributionOrchestrator
from configuration_distribution.distribution_abs import AbstractDistribution

RESOURCES = Path(__file__).resolve().parents[1]
TEST_CASES = RESOURCES / "tests" / "test_cases_product_configurations"
MANDATORY_BLOCKS = ["Context", "ConfigurationSelection", "RepetitionManager", "StopCondition", "DistributionMode"]


def _load(path: Path):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except ValueError:
        return None


def _product_configurations() -> List[Path]:
    """Every test case, and every other JSON file of `Resources` that has a `ConfigurationSelection` block (the scenarios)"""
    scenarios = [path for path in RESOURCES.rglob("*.json")
                 if TEST_CASES not in path.parents and "db" not in path.relative_to(RESOURCES).parts
                 and isinstance(_load(path), dict) and "ConfigurationSelection" in _load(path)]
    return sorted(TEST_CASES.glob("*.json")) + sorted(scenarios)


PRODUCT_CONFIGURATIONS = _product_configurations()
IDS = [str(path.relative_to(RESOURCES)) for path in PRODUCT_CONFIGURATIONS]


@pytest.mark.parametrize("path", PRODUCT_CONFIGURATIONS, ids=IDS)
def test_product_configuration_has_the_blocks_main_node_requires(path):
    assert [block for block in MANDATORY_BLOCKS if block not in _load(path)] == []


@pytest.mark.parametrize("path", PRODUCT_CONFIGURATIONS, ids=IDS)
def test_product_configuration_distribution_mode_builds_a_distribution(path):
    distribution = ConfigurationDistributionOrchestrator().get_distribution(_load(path)["DistributionMode"])

    assert isinstance(distribution, AbstractDistribution)
