import json
from typing import List, Mapping, Optional, Tuple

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


class FakeChannel:
    """Stands in for the channel of the listener's connection: records what is published on it"""

    def __init__(self):
        self.published = []

    def basic_publish(self, exchange, routing_key, properties, body):
        self.published.append({"exchange": exchange, "routing_key": routing_key,
                               "correlation_id": properties.correlation_id, "body": json.loads(body)})


class FakeFrontApi:
    """A test double of `API` in `tools/front_API.py`: records the events sent through it"""

    def __init__(self):
        self.events: List[Tuple[str, str, Mapping]] = []

    def send(self, message_type: str, message_subtype: str, **key_value_params):
        self.events.append((message_type, message_subtype, key_value_params))


@pytest.fixture(scope='function')
def channel():
    """The channel a request message arrives on, and replies are published on"""
    return FakeChannel()


@pytest.fixture(scope='function')
def api_events(reconf_module):
    """The events sent through the API of the module's experiment, in order, as (type, subtype, parameters)"""
    api = FakeFrontApi()
    reconf_module.experiment.api = api
    return api.events
