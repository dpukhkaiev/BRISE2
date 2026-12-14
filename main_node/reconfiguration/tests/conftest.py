from typing import Mapping, Optional

import pytest

from core_entities.experiment import Experiment
from configuration_selection.configuration_selection import ConfigurationSelection

from reconfiguration.reconfiguration_module import ReconfigurationModule


@pytest.fixture(scope='function')
def make_reconf_module(get_experiment):
    """
    A function that builds an experiment of a test case, its reconfiguration module and the ConfigurationSelection whose
    components the module changes, and returns the module and the ConfigurationSelection. `description_changes` replaces
    top-level blocks of the test case's description.
    """
    def _make_reconf_module(experiment_num: int = 0, description_changes: Optional[Mapping] = None):
        experiment_description, search_space = get_experiment(experiment_num)
        experiment_description.update(description_changes or {})
        experiment = Experiment(experiment_description, search_space)
        reconf_module = ReconfigurationModule(experiment)
        return reconf_module, ConfigurationSelection(experiment, reconf_module)

    return _make_reconf_module


@pytest.fixture(scope='function')
def reconfiguration_of_test_case_0(make_reconf_module):
    """The reconfiguration module of test case 0 and its ConfigurationSelection, built by one call"""
    return make_reconf_module(0)


@pytest.fixture(scope='function')
def reconf_module(reconfiguration_of_test_case_0):
    return reconfiguration_of_test_case_0[0]


@pytest.fixture(scope='function')
def cs(reconfiguration_of_test_case_0):
    return reconfiguration_of_test_case_0[1]
