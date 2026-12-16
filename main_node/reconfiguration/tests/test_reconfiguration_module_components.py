import copy

from configuration_selection.sampling.mersenne_twister import MersenneTwister
from configuration_selection.sampling.sobol_sequence import SobolSequence
from configuration_selection.model.optimizer.moea import MOEA
from configuration_selection.model.optimizer.random_search import RandomSearch
from configuration_selection.model.validator.mock_validator import MockValidator
from configuration_selection.model.validator.quality_validator import QualityValidator
from configuration_selection.model.candidate_selector.best_multi_point import BestMultiPoint
from configuration_selection.model.candidate_selector.random_multi_point import RandomMultiPoint
from configuration_selection.model.surrogate.tree_parzen_estimator import TreeParzenEstimator
from configuration_selection.model.surrogate.sklearn_wrapper import SklearnWrapper
from stop_condition.stop_condition_selector import StopConditionSelector
from stop_condition.bad_configuration_based import BadConfigurationBasedType
from stop_condition.time_based import TimeBased
from repeater.repeater_selector import RepeaterOrchestration
from repeater.quantity_based import QuantityBasedType
from repeater.acceptable_error_based import AcceptableErrorBasedType
from transfer_learning.multi_task_learning.few_shot import FewShotDecorator
from transfer_learning.transfer_expediency_determination.sampling_landmark_based import SamplingLandmarkBased

from reconfiguration.reconfiguration_module import ReconfigurationModule


class TestReconfigurationModuleComponents:

    def test_change_sampling_strategy(self, reconf_module:ReconfigurationModule, cs):
        """Test that the reconfiguration changes the sampling strategy"""

        # Assert first item is what the intial config definied
        assert len(cs.predictor.mapping_region_sampling_strategy) == 1
        assert isinstance(cs.predictor.mapping_region_sampling_strategy.popitem()[1], SobolSequence)

        desc = {"MersenneTwister": {"Seed": 1, "Type": "mersenne_twister"}}
        reconf_module.change_variant("SamplingStrategy", desc)
        reconf_module.check_for_reconfiguration()

        # Assert the sampling strategy changed
        assert len(cs.predictor.mapping_region_sampling_strategy) == 1
        assert isinstance(cs.predictor.mapping_region_sampling_strategy.popitem()[1], MersenneTwister)

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["SamplingStrategy"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_optimizer(self, reconf_module:ReconfigurationModule, cs):
        """Test that the reconfiguration changes the optimizer"""

        assert len(cs.predictor.mapping_region_model) == 1
        model = cs.predictor.mapping_region_model.popitem()[1]

        # Assert config was loaded correctly
        assert len(model.mapping_optimizer_objective) == 1
        assert isinstance(model.mapping_optimizer_objective.popitem()[0], MOEA)

        # Change
        desc = {"Instance": { "RandomSearch": {
            "SamplingSize": 96,
            "MultiObjective": False,
            "Type": "random_search"
        }}}
        reconf_module.change_variant("Optimizer", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        assert len(model.mapping_optimizer_objective) == 1
        optimizer = model.mapping_optimizer_objective.popitem()[0]
        assert isinstance(optimizer, RandomSearch)
        assert optimizer.sampling_size == desc["Instance"]["RandomSearch"]["SamplingSize"]

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model"]["Optimizer"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_validator(self, reconf_module:ReconfigurationModule, cs):

        assert len(cs.predictor.mapping_region_model) == 1
        model = cs.predictor.mapping_region_model.popitem()[1]

        # Assert config was loaded correctly
        assert model.internal_validator is None
        assert isinstance(model.external_validator, MockValidator)

        # Change
        desc = {"ExternalValidator": {
                    "QualityValidator": {
                        "Split": {
                            "HoldOut": {
                                "TrainingSet": 0.9
                            }
                        },
                        "QualityThreshold": 0.3,
                        "Type": "quality_validator"
                    }
                },
                "InternalValidator": {
                    "QualityValidator": {
                        "Split": {
                            "KFold": {
                                "NumberOfFolds": 4
                            }
                        },
                        "QualityThreshold": 0.65,
                        "Type": "quality_validator"
                    }
                }}
        reconf_module.change_variant("Validator", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        assert isinstance(model.internal_validator, QualityValidator)
        assert isinstance(model.external_validator, QualityValidator)

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model"]["Validator"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_candidate_selector(self, reconf_module:ReconfigurationModule, cs):

        assert len(cs.predictor.mapping_region_model) == 1
        model = cs.predictor.mapping_region_model.popitem()[1]

        # Assert config was loaded correctly
        assert isinstance(model.candidate_selector, BestMultiPoint)

        # Change
        number_of_points = 3
        desc = {"RandomMultiPointProposal": {
                        "NumberOfPoints": number_of_points,
                        "Type": "random_multi_point"
                    }}
        reconf_module.change_variant("CandidateSelector", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        assert isinstance(model.candidate_selector, RandomMultiPoint)
        assert model.candidate_selector.number_of_points == number_of_points

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model"]["CandidateSelector"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_surrogate(self, reconf_module:ReconfigurationModule, cs):

        assert len(cs.predictor.mapping_region_model) == 1
        model = cs.predictor.mapping_region_model.popitem()[1]

        # Assert config was loaded correctly
        assert isinstance(model.mapping_surrogate_objective.popitem()[0], TreeParzenEstimator)

        # Change
        desc = {"Instance": {
                        "LinearRegression": {
                            "MultiObjective": False,
                            "Type": "sklearn_model_wrapper",
                            "Class": "sklearn.linear_model.LinearRegression"
                        }
                    }}
        reconf_module.change_variant("Surrogate", desc)
        reconf_module.check_for_reconfiguration()
        
        # Assert change was successful
        surrogate = model.mapping_surrogate_objective.popitem()[0]
        assert isinstance(surrogate, SklearnWrapper)
        assert surrogate.feature_name == "LinearRegression"

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model"]["Surrogate"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_predictor(self, reconf_module:ReconfigurationModule, cs):

        old_predictor = cs.predictor
        assert len(cs.predictor.mapping_region_model) == 1

        # Change
        window_size = 0.5
        desc = {"WindowSize": window_size,
            "Model": {
                "Surrogate": {
                    "ConfigurationTransformers": {
                        "FloatTransformer": {
                            "SklearnFloatMinMaxScaler": {
                                "Type": "sklearn_float_transformer",
                                "Class": "sklearn.MinMaxScaler"
                            }
                        }
                    },
                    "Instance": {
                        "TreeParzenEstimator": {
                            "MultiObjective": False,
                            "Parameters": {
                                "top_n_percent": 30,
                                "random_fraction": 0.1,
                                "bandwidth_factor": 3.0,
                                "min_bandwidth": 0.001
                            },
                            "Type": "tree_parzen_estimator"
                        }
                    }
                },
                "Optimizer": {
                    "ConfigurationTransformers": {
                        "FloatTransformer": {
                            "SklearnFloatMinMaxScaler": {
                                "Type": "sklearn_float_transformer",
                                "Class": "sklearn.MinMaxScaler"
                            }
                        }
                    },
                    "ValueTransformers": {
                        "AcquisitionFunction": {
                            "TPE_EI": {
                                "Type": "tpe_ei"
                            }
                        }
                    },
                    "Instance": {
                        "MOEA": {
                            "Generations": 10,
                            "PopulationSize": 100,
                            "Algorithms": {
                                "GACO": {
                                    "MultiObjective": False
                                }
                            },
                            "Type": "moea"
                        }
                    }
                },
                "Validator": {
                    "ExternalValidator": {
                        "MockValidator": {
                            "Type": "mock_validator"
                        }
                    }
                },
                "CandidateSelector": {
                    "RandomMultiPointProposal": {
                        "NumberOfPoints": 1,
                        "Type": "random_multi_point"
                    }
                }
            }
        }
        reconf_module.change_variant("Predictor", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        assert len(cs.predictor.mapping_region_model) == 1
        model = cs.predictor.mapping_region_model.popitem()[1]

        assert isinstance(model.candidate_selector, RandomMultiPoint)
        assert cs.predictor.window_size == window_size
        assert old_predictor != cs.predictor

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_stop_condition(self, reconf_module:ReconfigurationModule):
        """Test that stop condition are changed"""
        experiment = reconf_module.experiment

        sc_selector = StopConditionSelector(reconf_module.executor.registry)
        old_scs = sc_selector.launch_stop_condition_threads(experiment.unique_id, experiment)
        old_sc_validator = sc_selector.stop_condition_validator


        assert len(old_scs) == 1
        assert isinstance(old_scs[0], BadConfigurationBasedType)

        # Change
        max_run_time_in_s = 10
        desc = {"Instance": {
                        "TimeBasedSC": {
                            "Parameters": {
                                "MaxRunTime": max_run_time_in_s,
                                "TimeUnit": "seconds"
                            },
                            "Type": "time_based",
                            "Name": "t"
                        }
                    },
                    "StopConditionTriggerLogic": {
                        "Expression": "t",
                        "InspectionParameters": {
                            "RepetitionPeriod": 1,
                            "TimeUnit": "seconds"
                        }
                    }}
        reconf_module.change_variant("StopCondition", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        assert len(sc_selector.stop_conditions) == 1
        assert isinstance(sc_selector.stop_conditions[0], TimeBased)
        assert sc_selector.stop_conditions[0].interval == max_run_time_in_s

        assert sc_selector.stop_condition_validator != old_sc_validator
        assert sc_selector.stop_condition_validator.expression == "t"

        # Assert old threads are stopped
        assert old_sc_validator.active is False

        for sc in old_scs:
            assert sc.active is False

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["StopCondition"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_repetition_manager(self, reconf_module:ReconfigurationModule):
        experiment = reconf_module.experiment

        rep_manager = RepeaterOrchestration(experiment_id=experiment.unique_id, effector_registry=reconf_module.executor.registry, experiment=experiment)

        # Assert config was loaded correctly
        repeater = rep_manager.get_repeater(False)
        assert isinstance(repeater, QuantityBasedType)
        assert repeater.max_tasks_per_configuration == 10
        
        # Change
        max_tasks = 7
        min_tasks = 2
        desc = {"MaxFailedTasksPerConfiguration": 1,
                "Instance": {
                    "AcceptableErrorBased": {
                        "MinTasksPerConfiguration": min_tasks,
                        "MaxTasksPerConfiguration": max_tasks,
                        "BaseAcceptableError": 3.0,
                        "ConfidenceLevel": 0.95,
                        "Type": "acceptable_error_based",
                        "ExperimentAware": {
                            "MaxAcceptableError": 50.0,
                            "RatioMax": 3.0,
                            "MinTasksPerUnderperformingConfiguration": 1
                        }
                    }
                }}
        reconf_module.change_variant("RepetitionManager", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        repeater = rep_manager.get_repeater(False)
        assert isinstance(repeater, AcceptableErrorBasedType)
        assert repeater.min_tasks_per_configuration == min_tasks
        assert repeater.max_tasks_per_configuration == max_tasks

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["RepetitionManager"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_transfer_learning(self, reconf_module:ReconfigurationModule, cs):
        experiment = reconf_module.experiment

        # Assert config was loaded correctly
        assert cs.transfer_is_enabled is True
        assert cs.transfer_learning_orchestrator is not None
        assert cs.transfer_learning_orchestrator.experiment_description == experiment.description

        # Change 1
        min_number_samples = 20
        desc = {"TransferExpediencyDetermination": {
            "SamplingLandmarkBased": {
                "MinNumberOfSamples": min_number_samples,
                "Type": "sampling_landmark_based",
                "Comparator": {
                    "NormDifference": {
                        "Type": "norm_difference_comparator"
                    }
                },
                "ExperimentsQuantity": {
                    "FixedQuantity": {
                        "NumberOfSimilarExperiments": 5
                    }
                }
            }
        },
        "MultiTaskLearning": {
            "Filters": {
                "FewShotMultiTask": {
                    "Type": "few_shot"
                }
            }
        }}
        reconf_module.change_variant("TransferLearning", desc)
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        conf_trans = cs.transfer_learning_orchestrator.transfer_submodules["Configuration_transfer"]
        model_trans = cs.transfer_learning_orchestrator.transfer_submodules["Model_transfer"]

        assert cs.transfer_is_enabled is True
        assert isinstance(conf_trans, FewShotDecorator)
        assert model_trans is None

        assert isinstance(cs.transfer_learning_orchestrator.ted_module, SamplingLandmarkBased)
        assert cs.transfer_learning_orchestrator.ted_module.min_number_of_samples == min_number_samples

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["TransferLearning"] = desc
        assert reconf_module._new_experiment_description == expected_desc

        # Change 2
        reconf_module.change_variant("TransferLearning", {})
        reconf_module.check_for_reconfiguration()

        # Assert change was successful
        assert cs.transfer_is_enabled is False
        assert cs.transfer_learning_orchestrator is None
