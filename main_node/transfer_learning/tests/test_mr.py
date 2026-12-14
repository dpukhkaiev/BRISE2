from typing import Dict, List, Tuple, Union
from copy import deepcopy

import numpy as np

from core_entities.experiment import Experiment
from core_entities.search_space import SearchSpace, get_search_space_record
from configuration_selection.configuration_selection import ConfigurationSelection
from configuration_selection.model.predictor import Predictor
from reconfiguration.reconfiguration_module import ReconfigurationModule
from transfer_learning.transfer_learning_module import TransferLearningOrchestrator
from transfer_learning.model_recommendation.dynamic_model_recommendation import DynamicModelRecommendation
from transfer_learning.model_recommendation.few_shot import FewShotRecommendation
from sklearn.gaussian_process import GaussianProcessRegressor
from tools.initial_config import load_experiment_setup
from tools.restore_db import RestoreDB


test_cases_folder = "./Resources/tests/test_cases_product_configurations/"
experiment_description_file = test_cases_folder + "test_case_0.json"
rdb = RestoreDB()

TIME_THRESHOLD = 0.5
FAST = 0.01
SLOW = 2.0
OBJECTIVE = {"Y1": {"Name": "Y1", "DataType": "float", "Minimization": True, "MinExpectedValue": 0, "MaxExpectedValue": 100}}

# a source's samples: the first three were sampled, the rest predicted by a model
SAMPLED = 3
SAMPLES = 12


class TestMR:
    def test_recommends_the_model_of_a_similar_experiment(self, get_workers, get_configurations_2_float):
        rdb.cleanup()
        rdb.restore()
        experiment, search_space = self.initialize_experiment()
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )

        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        tl = TransferLearningOrchestrator(experiment_id=experiment.unique_id,
                                          experiment_description=experiment.description)
        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = get_configurations_2_float[0]['Result']
        del results["Y3"]
        del results["Y4"]
        del results["Y5"]
        predicted[0].results = results
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        experiment.default_configuration = predicted[0]

        for i in range(1, 10):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)

            results = get_configurations_2_float[i]['Result']
            del results["Y3"]
            del results["Y4"]
            del results["Y5"]
            predicted[0].results = results
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True

            experiment.measured_configurations.append(predicted[0])
            experiment.database.write_one_record("Configuration", predicted[0].get_configuration_record())
            experiment.send_state_to_db()

        similar_experiments = tl.ted_module.analyse_experiments_similarity()

        mapping_region_model = tl.transfer_submodules["Model_transfer"].recommend_best_model(similar_experiments)
        assert "GaussianProcessRegressor" in mapping_region_model["Model"]["Surrogate"]["Instance"]

        """region = list(mapping_region_model.keys())[0]
        isinstance(region, Tuple)
        surrogate = list(mapping_region_model[region].mapping_surrogate_objective.keys())[0]
        assert isinstance(surrogate.surrogate_instance, GaussianProcessRegressor)"""

    def test_soft_threshold_recommends_a_model_that_builds_too_slowly(self, get_workers, get_configurations_2_float):
        rdb.restore()

        soft_constraint_skeleton = {
            "TransferLearning": {
                "TransferExpediencyDetermination": {
                    "SamplingLandmarkBased": {
                        "MinNumberOfSamples": 10,
                        "Type": "sampling_landmark_based",
                        "Comparator": {
                            "NormDifference": {
                                "Type": "norm_difference_comparator"
                            }
                        },
                        "ExperimentsQuantity": {
                            "FixedQuantity": {
                                "NumberOfSimilarExperiments": 1
                            }
                        }
                    }
                },
                "ModelRecommendation": {
                    "DynamicModelsRecommendation": {
                        "RecommendationGranularity": {
                            "Infinite": {
                                "Value": np.inf
                            }
                        },
                        "PerformanceMetric": {
                            "AverageRelativeImprovement": {}
                        },
                        "Type": "dynamic_model_recommendation",
                        "ThresholdType": "Soft",
                        "TimeToBuildModelThreshold": 0.01,
                        "TimeUnit": "seconds"
                    }
                }
            }
        }

        experiment, search_space = self.initialize_experiment(soft_constraint_skeleton)
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )

        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        tl = TransferLearningOrchestrator(experiment_id=experiment.unique_id,
                                          experiment_description=experiment.description)
        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = get_configurations_2_float[0]['Result']
        del results["Y3"]
        del results["Y4"]
        del results["Y5"]
        predicted[0].results = results
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        experiment.default_configuration = predicted[0]

        for i in range(1, 10):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)

            results = get_configurations_2_float[i]['Result']
            del results["Y3"]
            del results["Y4"]
            del results["Y5"]
            predicted[0].results = results
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True

            experiment.measured_configurations.append(predicted[0])
            experiment.database.write_one_record("Configuration", predicted[0].get_configuration_record())
            experiment.send_state_to_db()

        similar_experiments = tl.ted_module.analyse_experiments_similarity()

        mapping_region_model = tl.transfer_submodules["Model_transfer"].recommend_best_model(similar_experiments)
        assert mapping_region_model is not None

    def test_few_shot_transfers_the_model_of_a_similar_experiment(self, get_workers, get_configurations_2_float):
        rdb.restore()

        few_shot_skeleton = {
            "TransferLearning": {
                "TransferExpediencyDetermination": {
                    "SamplingLandmarkBased": {
                        "MinNumberOfSamples": 10,
                        "Type": "sampling_landmark_based",
                        "Comparator": {
                            "NormDifference": {
                                "Type": "norm_difference_comparator"
                            }
                        },
                        "ExperimentsQuantity": {
                            "FixedQuantity": {
                                "NumberOfSimilarExperiments": 1
                            }
                        }
                    }
                },
                "ModelRecommendation": {
                    "FewShotRecommendation": {
                        "Type": "few_shot"
                    }
                }
            }
        }
        experiment, search_space = self.initialize_experiment(few_shot_skeleton)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        tl = TransferLearningOrchestrator(experiment_id=experiment.unique_id,
                                          experiment_description=experiment.description)
        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = get_configurations_2_float[0]['Result']
        del results["Y3"]
        del results["Y4"]
        del results["Y5"]
        predicted[0].results = results
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        experiment.default_configuration = predicted[0]

        for i in range(1, 10):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)

            results = get_configurations_2_float[i]['Result']
            del results["Y3"]
            del results["Y4"]
            del results["Y5"]
            predicted[0].results = results
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True

            experiment.measured_configurations.append(predicted[0])
            experiment.database.write_one_record("Configuration", predicted[0].get_configuration_record())
            experiment.send_state_to_db()

        similar_experiments = tl.ted_module.analyse_experiments_similarity()

        mapping_region_model = tl.transfer_submodules["Model_transfer"].recommend_best_model(similar_experiments)
        assert "GaussianProcessRegressor" in mapping_region_model["Model"]["Surrogate"]["Instance"]
        
        """region = list(mapping_region_model.keys())[0]
        isinstance(region, Tuple)
        surrogate = list(mapping_region_model[region].mapping_surrogate_objective.keys())[0]
        assert isinstance(surrogate.surrogate_instance, GaussianProcessRegressor)"""

    def initialize_experiment(self, skeleton: Dict = None) -> Tuple[Experiment, SearchSpace]:
        experiment_description, search_space = load_experiment_setup(experiment_description_file)

        modified_description = experiment_description
        if skeleton is not None:
            modified_description = deepcopy(experiment_description)
            modified_description.update(deepcopy(skeleton))

        experiment = Experiment(modified_description, search_space)
        # main-node stores the description when it starts; TED reads the objectives of the target from it
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        return experiment, search_space


class TestModelOfTheLevel:

    def test_model_description_is_taken_from_the_level_of_the_region(self):
        """
        A single model description is shared by all regions on the same level, so the recommendation holds one
        description per model, the one that the source recorded for the regions of that level.
        """
        # test_case_15 holds 6 regions spread over 4 levels
        recommendation = _recommendation("Soft", test_case=15)
        _, search_space = load_experiment_setup(test_cases_folder + "test_case_15.json")
        predictor_block = recommendation.experiment_description["ConfigurationSelection"]["Predictor"]
        model_names = [name for name in predictor_block if "Model" in name]
        # the source recorded for each region the description of its level; the number of restarts marks the level
        source = _source("source", improvement_per_step=0.05, time_to_build=FAST,
                         n_restarts_optimizer=[region[0].level + 1 for region in search_space.regions])

        mapping = recommendation.recommend_best_model([source])

        assert mapping is not None
        assert set(mapping) == set(model_names)
        for level, model_name in enumerate(model_names):
            expected = _model(n_restarts_optimizer=level + 1)
            assert mapping[model_name]["Surrogate"] == expected["Surrogate"]
            assert mapping[model_name]["Optimizer"] == expected["Optimizer"]


class TestFewShotRecommendation:

    def test_recommends_the_surrogate_and_optimizer_that_each_model_of_the_source_used(self):
        """
        The last dump of the source holds one model per level of its search space, and the recommendation holds the
        surrogate and the optimizer that each of them used.
        """
        source = _FewShotSource()
        source.predict_until_dumped()

        mapping = source.recommendation().recommend_best_model([source.record()])

        used = source.experiment.description["ConfigurationSelection"]["Predictor"]
        assert set(mapping) == {"Model_0", "Model_1"}
        for model_name in mapping:
            assert mapping[model_name]["Surrogate"] == used[model_name]["Surrogate"]
            assert mapping[model_name]["Optimizer"] == used[model_name]["Optimizer"]

    def test_recommends_the_surrogate_that_the_source_was_reconfigured_to(self):
        """
        A model of the source that was reconfigured after its first dump is recommended as it was when the last dump was
        made.
        """
        source = _FewShotSource()
        source.predict_until_dumped()
        surrogate = deepcopy(source.experiment.description["ConfigurationSelection"]["Predictor"]["Model_1"]["Surrogate"])
        surrogate["Instance"]["TreeParzenEstimator"]["Parameters"]["top_n_percent"] = 25
        source.reconfiguration_module.change_variant("Surrogate", surrogate, ["Model_1"])
        source.reconfiguration_module.check_for_reconfiguration()
        source.predict_until_dumped()

        mapping = source.recommendation().recommend_best_model([source.record()])

        assert mapping["Model_1"]["Surrogate"] == surrogate

    def test_transfers_the_models_of_the_source_once(self):
        source = _FewShotSource()
        source.predict_until_dumped()
        recommendation = source.recommendation()

        assert recommendation.recommend_best_model([source.record()]) is not None
        assert recommendation.recommend_best_model([source.record()]) is None

    def test_recommends_nothing_when_the_source_has_no_dumped_models(self):
        description, _ = load_experiment_setup(test_cases_folder + "test_case_12.json")
        recommendation = FewShotRecommendation(description, "target")

        assert recommendation.recommend_best_model([{"Exp_unique_ID": "source", "Models_dumps": []}]) is None


class _FewShotSource:
    """A source experiment of test case 12 ('Model_0' and 'Model_1', one per level of its hierarchical space), run by a
    predictor, with its measured configurations, the first of them sampled. The optimizers' generations (7 and 11)
    mark the models."""

    MAX_PREDICTIONS_UNTIL_DUMPED = 10  # After this many predictions without a dump, the test fails.

    def __init__(self):
        description, search_space = load_experiment_setup(test_cases_folder + "test_case_12.json")
        description = deepcopy(description)
        predictor_block = description["ConfigurationSelection"]["Predictor"]
        predictor_block["Model_0"]["Optimizer"]["Instance"]["MOEA"]["Generations"] = 7
        predictor_block["Model_1"]["Optimizer"]["Instance"]["MOEA"]["Generations"] = 11
        self.experiment = Experiment(description, search_space)
        self.reconfiguration_module = ReconfigurationModule(self.experiment)
        self.predictor = Predictor(self.experiment.unique_id, self.experiment.description, search_space,
                                   self.reconfiguration_module.executor.registry)
        self.measured = []
        self.rng = np.random.default_rng(0)
        for _ in range(30):
            self._measure(self.predictor.predict(self.measured, sample=True)[0])

    def predict_until_dumped(self):
        """Predict until the predictor dumps one more combination of models (one that built in the call)."""
        dumps = len(self.predictor.hierarchical_models_dumps)
        for _ in range(self.MAX_PREDICTIONS_UNTIL_DUMPED):
            self._measure(self.predictor.predict(self.measured)[0])
            if len(self.predictor.hierarchical_models_dumps) > dumps:
                return
        raise AssertionError("the predictor dumped no models")

    def record(self) -> dict:
        """The record of the source experiment as the target reads it, with the models dumped by the predictor."""
        return {"Exp_unique_ID": "source", "Models_dumps": self.predictor.hierarchical_models_dumps}

    def recommendation(self) -> FewShotRecommendation:
        """A few-shot recommendation of a target with the description of the source."""
        return FewShotRecommendation(self.experiment.description, "target")

    def _measure(self, configuration):
        configuration.results = {"Y1": float(self.rng.uniform())}
        configuration.status["measured"] = True
        self.measured.append(configuration)


def _model(n_restarts_optimizer: int) -> dict:
    """The description of the model that predicted a source's configurations. The `n_restarts_optimizer` of its Gaussian
    process regressor identifies the model, and the generations of its optimizer are ten times that number."""
    float_scaler = {"FloatTransformer": {"SklearnFloatMinMaxScaler": {"Type": "sklearn_float_transformer",
                                                                      "Class": "sklearn.MinMaxScaler"}}}
    return {"Surrogate": {"ConfigurationTransformers": deepcopy(float_scaler),
                          "Instance": {"GaussianProcessRegressor": {
                              "MultiObjective": "True",
                              "Parameters": {"n_restarts_optimizer": n_restarts_optimizer},
                              "Type": "sklearn_model_wrapper",
                              "Class": "sklearn.gaussian_process.GaussianProcessRegressor"}}},
            "Objectives_surrogate": deepcopy(OBJECTIVE),
            "Optimizer": {"ConfigurationTransformers": deepcopy(float_scaler),
                          "Instance": {"MOEA": {"Generations": 10 * n_restarts_optimizer, "PopulationSize": 100,
                                                "Algorithms": {"GACO": {}}, "Type": "moea"}}},
            "Objectives_optimizer": deepcopy(OBJECTIVE)}


def _source(name: str, improvement_per_step: float, time_to_build: float,
            n_restarts_optimizer: Union[int, List[int]]) -> dict:
    """A source experiment record. Its first configurations were sampled, the later ones predicted by models.
    :param improvement_per_step: share of the start value by which the best result improves with each configuration
    :param time_to_build: seconds that the predicting models took to build
    :param n_restarts_optimizer: the `n_restarts_optimizer` of the Gaussian process regressor of a region's model, which
        also marks that model in the tests: one number for a space with one region, or a list with one number per region
    """
    n_restarts = [n_restarts_optimizer] if isinstance(n_restarts_optimizer, int) else n_restarts_optimizer
    samples = []
    for index in range(SAMPLES):
        if index < SAMPLED:
            prediction_info = {str(region): {"Model": [], "time_to_build": 0} for region in range(len(n_restarts))}
        else:
            prediction_info = {str(region): {"Model": [_model(n)], "time_to_build": time_to_build}
                               for region, n in enumerate(n_restarts)}
        samples.append({"type": 0, "parameters": {}, "results": {"Y1": 1.0}, "prediction_info": prediction_info})
    curve = [{"Y1": 100.0 * (1 - improvement_per_step * index)} for index in range(SAMPLES)]
    return {"Exp_unique_ID": name, "Samples": samples, "Current_best_curve": curve, "Models_dumps": []}


def _recommendation(threshold_type: str, test_case: int = 0) -> DynamicModelRecommendation:
    """A recommendation of a target experiment (a test case) whose database holds the state and the search space it reads."""
    rdb.cleanup()
    description, search_space = load_experiment_setup(test_cases_folder + "test_case_{}.json".format(test_case))
    description = deepcopy(description)
    description.setdefault("TransferLearning", {})["ModelRecommendation"] = {
        "DynamicModelsRecommendation": {
            "RecommendationGranularity": {"Infinite": {"Value": np.inf}},
            "PerformanceMetric": {"AverageRelativeImprovement": {"Type": "average_relative_improvement"}},
            "Type": "dynamic_model_recommendation",
            "ThresholdType": threshold_type,
            "TimeToBuildModelThreshold": TIME_THRESHOLD,
            "TimeUnit": "seconds",
        }
    }
    experiment = Experiment(description, search_space)
    experiment.database.write_one_record("Search_space", get_search_space_record(search_space, experiment.unique_id))
    experiment.send_state_to_db()
    return DynamicModelRecommendation(experiment.description, experiment.unique_id)


def _n_restarts_of_recommended_model(mapping) -> int:
    assert mapping is not None
    (recommended,) = mapping.values()
    (surrogate_description,) = recommended["Surrogate"]["Instance"].values()
    return surrogate_description["Parameters"]["n_restarts_optimizer"]


class TestSoftThreshold:

    def test_recommends_the_best_source_when_every_source_with_a_good_improvement_is_slow(self):
        recommendation = _recommendation("Soft")
        sources = [_source("slow", improvement_per_step=0.05, time_to_build=SLOW, n_restarts_optimizer=1)]

        mapping = recommendation.recommend_best_model(sources)

        assert _n_restarts_of_recommended_model(mapping) == 1

    def test_skips_a_slow_source_for_a_fast_one_that_is_still_above_the_average_improvement(self):
        recommendation = _recommendation("Soft")
        # improvements of about 0.059, 0.052 and 0.010 a step: the average is 0.040
        sources = [_source("slow", improvement_per_step=0.05, time_to_build=SLOW, n_restarts_optimizer=1),
                   _source("fast", improvement_per_step=0.045, time_to_build=FAST, n_restarts_optimizer=2),
                   _source("poor", improvement_per_step=0.01, time_to_build=FAST, n_restarts_optimizer=3)]

        mapping = recommendation.recommend_best_model(sources)

        assert _n_restarts_of_recommended_model(mapping) == 2

    def test_recommends_the_best_source_when_the_improvement_is_not_good_anywhere(self):
        recommendation = _recommendation("Soft")
        sources = [_source("stagnating", improvement_per_step=0.0, time_to_build=SLOW, n_restarts_optimizer=1)]

        mapping = recommendation.recommend_best_model(sources)

        assert _n_restarts_of_recommended_model(mapping) == 1

    def test_recommends_nothing_when_no_source_has_a_metric(self):
        recommendation = _recommendation("Soft")
        source = _source("unpredicted", improvement_per_step=0.05, time_to_build=FAST, n_restarts_optimizer=1)
        for sample in source["Samples"]:
            sample["prediction_info"] = {"0": {"Model": [], "time_to_build": 0}}

        assert recommendation.recommend_best_model([source]) is None


class TestHardThreshold:

    def test_recommends_nothing_when_every_source_is_slow(self):
        recommendation = _recommendation("Hard")
        sources = [_source("slow", improvement_per_step=0.05, time_to_build=SLOW, n_restarts_optimizer=1)]

        assert recommendation.recommend_best_model(sources) is None

    def test_recommends_a_fast_source_after_a_slow_one_with_a_better_improvement(self):
        recommendation = _recommendation("Hard")
        sources = [_source("slow", improvement_per_step=0.05, time_to_build=SLOW, n_restarts_optimizer=1),
                   _source("fast", improvement_per_step=0.02, time_to_build=FAST, n_restarts_optimizer=2)]

        mapping = recommendation.recommend_best_model(sources)

        assert _n_restarts_of_recommended_model(mapping) == 2
