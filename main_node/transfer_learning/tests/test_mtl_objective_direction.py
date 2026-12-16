from typing import List

import pytest

from core_entities.configuration import Configuration
from core_entities.experiment import Experiment
from default_config_handler.default_configuration_handler_orchestrator import DefaultConfigHandlerOrchestrator
from transfer_learning.multi_task_learning.few_shot import FewShotDecorator
from transfer_learning.multi_task_learning.multi_task_learning_abs import MultiTaskLearning
from transfer_learning.multi_task_learning.only_best import OnlyBestDecorator


class SourceConfigurations(MultiTaskLearning):
    """The configurations of a source experiment, as the base of a decorator."""

    def __init__(self, experiment: Experiment, configurations: List[Configuration]):
        super().__init__(experiment.description, experiment.unique_id)
        self.configurations = configurations

    def transfer_configurations(self, similar_experiments: List) -> List[Configuration]:
        return self.configurations


def _configurations(experiment: Experiment, *results: float) -> List[Configuration]:
    """One configuration per result, with the parameters of the experiment's default configuration"""
    default_configuration = DefaultConfigHandlerOrchestrator().get_default_configuration_handler(experiment).get_default_configuration()
    configurations = []
    for result in results:
        configuration = Configuration(default_configuration.parameters, Configuration.Type.TEST, experiment.unique_id)
        configuration.results = {"Y1": result}
        configurations.append(configuration)
    return configurations


@pytest.fixture(params=[True, False], ids=["minimized", "maximized"])
def minimization(request) -> bool:
    return request.param


@pytest.fixture
def experiment(get_experiment, minimization) -> Experiment:
    # test_case_11 has the single objective Y1, maximized
    description, search_space = get_experiment(11)
    description["Context"]["TaskConfiguration"]["Objectives"]["Y1"]["Minimization"] = minimization
    return Experiment(description, search_space)


class TestFewShotDecorator:

    def test_the_best_configuration_by_the_direction_of_the_objective_is_transferred(self, experiment, minimization):
        configurations = _configurations(experiment, 30, 10, 50, 20)
        decorator = FewShotDecorator(experiment.description, experiment.unique_id, SourceConfigurations(experiment, configurations))

        transferred = decorator.transfer_configurations([])

        assert [c.results["Y1"] for c in transferred] == ([10] if minimization else [50])


class TestOnlyBestDecorator:

    def test_the_configurations_not_worse_than_the_average_are_transferred(self, experiment, minimization):
        configurations = _configurations(experiment, 20, 10, 30)  # average 20, equal to the first
        decorator = OnlyBestDecorator(experiment.description, experiment.unique_id, SourceConfigurations(experiment, configurations))

        transferred = decorator.transfer_configurations([])

        assert [c.results["Y1"] for c in transferred] == ([20, 10] if minimization else [20, 30])
