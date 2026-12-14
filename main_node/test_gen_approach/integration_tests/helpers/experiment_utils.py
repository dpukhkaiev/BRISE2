import json
from traceback import print_stack
from pathlib import Path

from default_config_handler.default_configuration_handler_orchestrator import (
    DefaultConfigHandlerOrchestrator,
)


from core_entities.search_space import get_search_space_record

from core_entities.search_space import SearchSpace

from core_entities.experiment import Experiment

from configuration_selection.configuration_selection import ConfigurationSelection
from reconfiguration.reconfiguration_module import ReconfigurationModule

PHASE1_OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "test_generation" / "output_configs"


def load_phase1_config(config_filename: str):
    """Load a Phase 1 output config by filename.

    Returns (experiment_description, search_space) — same as load_experiment_setup.
    Path is relative to main_node/ (where pytest is run from).
    """
    path = PHASE1_OUTPUT_DIR / config_filename
    with open(path) as f:
        exp_desc = json.load(f)
    search_space = SearchSpace(exp_desc["Context"]["SearchSpace"])
    return exp_desc, search_space


def create_experiment_from_test_case(test_case_number: int, get_experiment_fixture):
    try:
        experiment_description, search_space = get_experiment_fixture(test_case_number)
        if experiment_description is None or search_space is None:
            return None, None, None

        experiment = Experiment(experiment_description, search_space)
        return experiment, experiment_description, search_space

    except Exception as e:
        print(f"Failed to create experiment from test case {test_case_number}: {e}")
        print_stack()
        return None, None, None


def get_objective_count(experiment: Experiment):
    try:
        objectives = experiment.description["Context"]["TaskConfiguration"][
            "Objectives"
        ]
        return len(objectives.keys())
    except (KeyError, TypeError, AttributeError):
        return None


def get_parameter_types(experiment: Experiment):
    try:
        search_space_str = json.dumps(experiment.description["Context"]["SearchSpace"])

        # all_types includes int-cat
        if "OrdinalHyperparameter" in search_space_str:
            return "all_types"
        elif "NominalHyperparameter" in search_space_str:
            return "float_nom"
        elif "FloatHyperparameter" in search_space_str:
            return "2_float"
        else:
            return None
    except (KeyError, TypeError, AttributeError):
        return None


def has_default_config_handler(experiment: Experiment):
    try:
        return "DefaultConfigurationHandler" in experiment.description.keys()
    except (AttributeError, TypeError):
        return False


def has_transfer_learning(experiment: Experiment):
    try:
        return "TransferLearning" in experiment.description.keys()
    except (AttributeError, TypeError):
        return False


def write_experiment_to_db(experiment: Experiment, search_space: SearchSpace):
    try:
        experiment.database.write_one_record(
            "Experiment_description", experiment.get_experiment_description_record()
        )
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        return True
    except Exception as e:
        print(f"Failed to write experiment to database: {e}")
        print_stack()
        return False


def get_configuration_fixture_name(parameter_types: str):
    return f"get_configurations_{parameter_types}"


def create_configuration_selection(experiment: Experiment):
    try:
        return ConfigurationSelection(experiment, ReconfigurationModule(experiment))
    except Exception as e:
        print(f"Failed to create ConfigurationSelection: {e}")
        print_stack()
        return None


def get_surrogate_type_from_description(experiment: Experiment):
    try:
        predictor_config = experiment.description.get("ConfigurationSelection", {}).get(
            "Predictor", {}
        )

        if "Model" in predictor_config:
            surrogate_instance = (
                predictor_config["Model"].get("Surrogate", {}).get("Instance", {})
            )
            if surrogate_instance:
                return list(surrogate_instance.keys())[0]

        if "Model_0" in predictor_config:
            surrogate_instance = (
                predictor_config["Model_0"].get("Surrogate", {}).get("Instance", {})
            )
            if surrogate_instance:
                return list(surrogate_instance.keys())[0]

        # Fallback ->search for any "Model_N" key
        for key in predictor_config.keys():
            if key.startswith("Model"):
                surrogate_instance = (
                    predictor_config[key].get("Surrogate", {}).get("Instance", {})
                )
                if surrogate_instance:
                    return list(surrogate_instance.keys())[0]

        return None

    except (KeyError, TypeError, AttributeError, IndexError):
        return None


def get_min_samples_for_tl(experiment: Experiment):
    try:
        if not has_transfer_learning(experiment):
            return None

        min_samples = experiment.description["TransferLearning"][
            "TransferExpediencyDetermination"
        ]["SamplingLandmarkBased"]["MinNumberOfSamples"]
        return min_samples - 1
    except (KeyError, TypeError, AttributeError):
        return None


def get_default_configuration(experiment: Experiment):
    try:
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(
            experiment=experiment
        )
        return default_config_handler.get_default_configuration()
    except Exception as e:
        print(f"Failed to get default configuration: {e}")
        print_stack()
        return None
