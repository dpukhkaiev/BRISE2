import base64
import datetime
import glob
import hashlib
import json
import logging
import os
import pickle
import shutil
import time
import uuid
from copy import deepcopy
from functools import wraps
from threading import Lock, Thread
from typing import Optional, Union

import numpy as np
import pika
from core_entities.search_space import SearchSpace
from tools.initial_config import load_experiment_setup


class BRISEBenchmarkRunner:
    """
       Class for building and running the benchmarking scenarios.
    """

    def __init__(self, host_event_service: str, port_event_service: int, results_storage: str):
        """
        Initializes benchmarking client.
        :param host_event_service: str. URL of event service. For example "http://main-node:49152"
        :param port_event_service: str. access port of event service
        :param results_storage: str. Folder where to store benchmark results (dump files of experiments).
        """
        os.sys.argv.pop()  # Because load_experiment_description will consider 'benchmark' as Experiment Description.
        self._base_experiment_description = None
        self._base_search_space = None
        self._experiment_timeout = float('inf')
        self.results_storage = results_storage if results_storage[-1] == "/" else results_storage + "/"
        self.main_api_client = MainAPIClient(host_event_service, port_event_service, results_storage)
        self.logger = logging.getLogger(__name__)
        self.counter = 1
        self.experiments_to_be_performed = []   # List of experiment IDs
        self.is_calculating_number_of_experiments = False

    @property
    def base_experiment_description(self):
        return deepcopy(self._base_experiment_description)

    @base_experiment_description.setter
    def base_experiment_description(self, description):
        if not self._base_experiment_description:
            self._base_experiment_description = deepcopy(description)
        else:
            self.logger.error("Unable to update Experiment Description: Read-only property.")

    def _benchmarkable(benchmarking_function):
        """
        Decorator that enables a pre-calculation of a number of experiments in implemented benchmark scenario
        without actually running them. It is not essential for benchmarking, but could be useful.
        NOTE: This method should be used ONLY as a decorator for other BRISEBenchmark object methods!
        :return: original function, wrapped by wrapper.
        """
        @wraps(benchmarking_function)
        def wrapper(self, *args, **kwargs):
            logging.info("Calculating number of Experiments to perform during benchmark.")
            self.is_calculating_number_of_experiments = True
            logging_level = self.logger.level
            self.logger.setLevel(logging.WARNING)
            benchmarking_function(self, *args, **kwargs)
            self.logger.setLevel(logging_level)
            logging.info(
                "Benchmark is going to run %s unique Experiments (please, take into account the repetitions as well)."
                % len(self.experiments_to_be_performed))
            self.is_calculating_number_of_experiments = False
            return benchmarking_function(self, *args, **kwargs)
        return wrapper

    def execute_experiment(self,
                           experiment_description: dict,
                           search_space: SearchSpace = None,
                           number_of_repetitions: int = 3):
        """
         Check how many dumps are available for particular Experiment Description.

         :param experiment_description: Dict. Experiment Description
         :param search_space: Hyperparameter. Initialized Hyperparameter object.
         :param number_of_repetitions: int. number of times to execute the same Experiment.

         :return: int. Number of times experiment dump was found in a storage.
        """
        experiment_id = hashlib.sha1(json.dumps(experiment_description, sort_keys=True).encode("utf-8")).hexdigest()
        search_space = search_space if search_space else self._base_search_space

        number_of_available_repetitions = sum(experiment_id in file for file in os.listdir(self.results_storage))
        need_to_execute = max(number_of_repetitions - number_of_available_repetitions, 0)

        if self.is_calculating_number_of_experiments:
            self.experiments_to_be_performed.extend([experiment_id] * need_to_execute)
        else:
            self.counter += number_of_available_repetitions
            self.logger.info("Available repetitions: %s of %s", number_of_available_repetitions, number_of_repetitions)
            while number_of_available_repetitions < number_of_repetitions:
                self.logger.info(f"Executing Experiment #{self.counter} out of "
                                 f"{len(self.experiments_to_be_performed) * number_of_repetitions}. "
                                 f"ID: {experiment_id}. Repetition: {number_of_available_repetitions}.")
                if self.main_api_client.perform_experiment(experiment_description,
                                                           search_space,
                                                           wait_for_results=self._experiment_timeout):
                    self.logger.info("Experiment performed!")
                    number_of_available_repetitions += 1
                    self.counter += 1
            return number_of_repetitions

    def move_redundant_experiments(self, location: str):
        """
        Move all experiment dumps that are not part of current benchmark to separate 'location' folder.
        :param location: (str). Folder path where redundant experiment dumps will be stored.
        """
        os.makedirs(location, exist_ok=True)

        # Mark what to move
        redundant_experiment_files = glob.glob(self.results_storage + "*.pkl")
        for experiment_id in self.experiments_to_be_performed:
            for file in redundant_experiment_files:
                if experiment_id in file:
                    redundant_experiment_files.remove(file)

        # Move
        for file in redundant_experiment_files:
            shutil.move(file, location + os.path.basename(file))

    @_benchmarkable
    def benchmark_test(self):
        """
        This is an EXAMPLE of a benchmark scenario, utilized for testing purposes.
        While benchmarking BRISE, one would like to see the influence of changing its product configuration on the
            overall process of running BRISE, on the results quality and on the effort.

            In this particular example, the benchmark described in following way:
                1. Using base Experiment Description from the test suite.
                2. Changing ONE feature at a time.
                    2.1. For each Transfer Learning type.
                    2.2. For each Target System Scenario (test_#).
                3. Execute BRISE with this changed Experiment Description 3 times and save Experiment dump after
                    each execution.

            Do not forget to call your benchmarking scenario in a code block of the `run_benchmark` function,
            highlighted by
            # ---    Add User defined benchmark scenarios execution below

            :return: int, number of Experiments that were executed and experiment dumps are stored.
            """
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_0.json")
        self._experiment_timeout = 5 * 60
        basic_skeleton = {  # noqa: F841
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
                        "ThresholdType": "Hard",
                        "TimeToBuildModelThreshold": 0.5,
                        "TimeUnit": "seconds"
                    }
                },
                "MultiTaskLearning": {
                    "Filters": {
                        "OnlyBestConfigurations": {
                            "Type": "only_best"
                        }
                    }
                }
            }
        }
        clustering_skeleton = {  # noqa: F841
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
                            "AdaptiveQuantity": {
                                "Clustering": {
                                    "MeanShift": {
                                        "Type": "mean_shift_clustering",
                                        "BandwidthType": "Fixed",
                                        "bandwidth": 0.3,
                                        "quantile": 0.3
                                    }
                                }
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
                        "ThresholdType": "Hard",
                        "TimeToBuildModelThreshold": 0.5,
                        "TimeUnit": "seconds"
                    }
                },
                "MultiTaskLearning": {
                    "Filters": {
                        "OnlyBestConfigurations": {
                            "Type": "only_best"
                        }
                    }
                }
            }
        }
        no_tl_skeleton = {
            "TransferLearning": {
                "TransferExpediencyDetermination": {
                    "SamplingLandmarkBased": {
                        "MinNumberOfSamples": 1,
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
                }
            }
        }
        mr_skeleton = {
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
                        "ThresholdType": "Hard",
                        "TimeToBuildModelThreshold": 0.5,
                        "TimeUnit": "seconds"
                    }
                }
            }
        }
        mr_skeleton_finite_granularity = {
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
                            "Finite": {
                                "Value": 1
                            }
                        },
                        "PerformanceMetric": {
                            "AverageRelativeImprovement": {}
                        },
                        "Type": "dynamic_model_recommendation",
                        "ThresholdType": "Hard",
                        "TimeToBuildModelThreshold": 0.5,
                        "TimeUnit": "seconds"
                    }
                }
            }
        }
        mtl_skeleton = {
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
                "MultiTaskLearning": {
                    "Filters": {
                        "OnlyBestConfigurations": {
                            "Type": "only_best"
                        },
                        "OldNewRatio": {
                            "Type": "old_new_ratio",
                            "OldNewConfigsRatio": 0.5
                        }
                    }
                }
            }
        }
        experiment_description = self.base_experiment_description

        # benchmarking basic tl setting
        for num_samples in range(1, 10):
            experiment_description['TransferLearning']['TransferExpediencyDetermination']["SamplingLandmarkBased"][
                "MinNumberOfSamples"] = num_samples
            self.execute_experiment(experiment_description)

        # benchmarking no tl setting
        experiment_description.update(deepcopy(no_tl_skeleton))
        self.execute_experiment(experiment_description)

        # benchmarking mr
        for time_to_build_threshold in [0.1, 0.2, 0.3, 0.4, 0.5, 1.0]:
            experiment_description.update(deepcopy(mr_skeleton))
            experiment_description['TransferLearning']['ModelRecommendation']['DynamicModelsRecommendation'][
                'TimeToBuildModelThreshold'] = time_to_build_threshold
            self.execute_experiment(experiment_description)

        for recommendation_granularity in [1, 5, 10, 20, 30, 50]:
            experiment_description.update(deepcopy(mr_skeleton_finite_granularity))
            experiment_description['TransferLearning']['ModelRecommendation']['DynamicModelsRecommendation'][
                'RecommendationGranularity']['Finite']['Value'] = recommendation_granularity
            self.execute_experiment(experiment_description)

        # benchmarking mtl
        for old_new_configs_ratio in [0.1, 0.2, 0.3, 0.4, 0.5, 1.0]:
            experiment_description.update(deepcopy(mtl_skeleton))
            experiment_description['TransferLearning']['MultiTaskLearning']['Filters']['OldNewRatio'][
                'OldNewConfigsRatio'] = old_new_configs_ratio
            self.execute_experiment(experiment_description)

        return self.counter
    
    @_benchmarkable
    def benchmark_distribution_modes(self):
        """
        Benchmarks the influence of DistributionMode.

        1. Runs a baseline using AsynchronousDistribution.
        2. Sweeps through various batch sizes for BatchedDistribution.
        3. Sweeps through various batch sizes for HybridDistribution.
        """
        self.logger.info('In Benchmark function ...')

        self._experiment_timeout = 5 * 60

        self.logger.info("Load Configuration: ...")
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/EnergyExperiment_Bdistr.json")

        # --- Define Skeletons ---
        # ! DistributionMode is an xor group: the parameters of a strategy belong
        # ! inside the selected strategy, so that 'update' swaps the whole group.

        # Skeleton 1: Asynchronous (Baseline)
        async_skeleton = {
            "DistributionMode": {
                "AsynchronousDistribution": {
                    "Type": "asynchronous_distribution"
                }
            }
        }

        # Skeleton 2: Batched (Template sweeping)
        batched_skeleton = {
            "DistributionMode": {
                "BatchedDistribution": {
                    "BatchSize": 1,
                    "Type": "batched_distribution"
                }
            }
        }

        # Skeleton 3: Hybrid (Template sweeping)
        hybrid_skeleton = {
            "DistributionMode": {
                "HybridDistribution": {
                    "BatchSize": 1,
                    "InitialTimeoutInSeconds": 5.0,
                    "Type": "hybrid_distribution"
                }
            }
        }

        # Get the base experiment description
        experiment_description = self.base_experiment_description

        # --- 1. Run Baseline (Async) ---
        self.logger.info("Executing benchmark: AsynchronousDistribution")
        experiment_description.update(deepcopy(async_skeleton))
        self.execute_experiment(experiment_description)

        # --- 2. Run Batched Sweep ---
        batched_sizes_to_test = [9]
        hybrid_sizes_to_test = [6, 7, 8, 9]

        for size in batched_sizes_to_test:
            self.logger.info(f"Executing benchmark: BatchedDistribution with size {size}")

            # Reset the config to the batched skeleton
            experiment_description.update(deepcopy(batched_skeleton))
            experiment_description['DistributionMode']['BatchedDistribution']['BatchSize'] = size

            # Execute the run
            self.execute_experiment(experiment_description)

        # --- 3. Run Hybrid Sweep ---
        for size in hybrid_sizes_to_test:
            self.logger.info(f"Executing benchmark: HybridDistribution with size {size}")

            # Reset the config to the hybrid skeleton
            experiment_description.update(deepcopy(hybrid_skeleton))
            experiment_description['DistributionMode']['HybridDistribution']['BatchSize'] = size

            # Execute the run
            self.execute_experiment(experiment_description)

        return self.counter

    @_benchmarkable
    def fill_db(self):
        """
        Runs every product configuration of Resources/tests/db/fill_db once for each default configuration handler and
        each sampling strategy, to fill the test database. A run samples MinNumberOfSamples configurations before its
        first prediction, and a later experiment takes it as a source only if its landmarks, the first of them, are the
        same, which needs the same search space, sampler with its seed and default configuration handler.
        """
        # a run stops at the number of configurations that gives its source predictions to transfer after the landmarks, or
        # at the time that bounds the slow ones (the search spaces of all parameter types take minutes for these); the
        # client terminates a run that outlasts its timeout, which is longer than the time stop
        self._experiment_timeout = 6 * 60
        stop_condition = {
            "Instance": {
                "QuantityBasedSC": {
                    "Parameters": {
                        "MaxConfigs": 30
                    },
                    "Type": "quantity_based",
                    "Name": "q"
                },
                "TimeBasedSC": {
                    "Parameters": {
                        "MaxRunTime": 4,
                        "TimeUnit": "minutes"
                    },
                    "Type": "time_based",
                    "Name": "t"
                }
            },
            "StopConditionTriggerLogic": {
                "Expression": "q or t",
                "InspectionParameters": {
                    "RepetitionPeriod": 1,
                    "TimeUnit": "seconds"
                }
            }
        }
        sampling_strategies = [
            {"Sobol": {"Seed": 1, "Type": "sobol"}},
            {"MersenneTwister": {"Seed": 1, "Type": "mersenne_twister"}}
        ]
        # no block: the basic handler, which takes the default values of the parameters
        default_configuration_handlers = [
            None,
            {"RandomDCH": {"Type": "random_default_config_handler"}}
        ]
        # a batched distribution waits for a wave of BatchSize configurations, which fewer workers cannot fill
        distribution_mode = {"AsynchronousDistribution": {"Type": "asynchronous_distribution"}}
        min_number_of_samples = 10

        for path in sorted(glob.glob("./Resources/tests/db/fill_db/*.json")):
            for default_configuration_handler in default_configuration_handlers:
                for sampling_strategy in sampling_strategies:
                    experiment_description, search_space = load_experiment_setup(path)
                    experiment_description["StopCondition"] = deepcopy(stop_condition)
                    experiment_description["DistributionMode"] = deepcopy(distribution_mode)
                    experiment_description["ConfigurationSelection"]["SamplingStrategy"] = deepcopy(sampling_strategy)
                    experiment_description.pop("DefaultConfigurationHandler", None)
                    if default_configuration_handler is not None:
                        experiment_description["DefaultConfigurationHandler"] = deepcopy(default_configuration_handler)
                    for expediency in experiment_description["TransferLearning"]["TransferExpediencyDetermination"].values():
                        expediency["MinNumberOfSamples"] = min_number_of_samples
                    self.execute_experiment(experiment_description, search_space, number_of_repetitions=1)

        return self.counter
    
    @_benchmarkable
    def dynamic_reconf_stresstest(self):
        """Test that no crashes or failures happen due to the reconfiguration"""

        reconf_sampling_and_candidate = {
                "Reconfiguration": {
                    "AfterXConfigurations_0": {
                        "amount": 5,
                        "performAmount": 1,
                        "vp": "SamplingStrategy",
                        "description": {"Sobol": {"Seed": 1, "Type": "sobol"}}
                    },
                    "AfterXConfigurations_1": {
                        "amount": 10,
                        "performAmount": 1,
                        "vp": "CandidateSelector",
                        "description": {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}
                    }
                }
            }

        reconf_stop_condition = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 5,
                    "performAmount": 1,
                    "vp": "StopCondition",
                    "description": {"Instance": {
                        "TimeBasedSC": {
                            "Parameters": {
                                    "MaxRunTime": 10,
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
                        }
                    }
                }
            }
        }

        reconf_optimizer = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 5,
                    "performAmount": 1,
                    "vp": "Optimizer",
                    "description": {"Instance": { "RandomSearch": {
                        "SamplingSize": 96,
                        "MultiObjective": False,
                        "Type": "random_search"
                    }}}
                }
            }
        }

        reconf_validator = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 5,
                    "performAmount": 1,
                    "vp": "Validator",
                    "description": {
                        "ExternalValidator": {
                            "QualityValidator": {
                                "Split": {
                                    "HoldOut": {
                                        "TrainingSet": 0.6
                                    }
                                },
                                "QualityThreshold": 0.3,
                                "Type": "quality_validator"
                            }
                        }
                    }
                }
            }
        }

        reconf_surrogate = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 5,
                    "performAmount": 1,
                    "vp": "Surrogate",
                    "description":{
                        "Instance": {
                            "LinearRegression": {
                                "MultiObjective": False,
                                "Type": "sklearn_model_wrapper",
                                "Class": "sklearn.linear_model.LinearRegression"
                            }
                        }
                    }
                }
            }
        }

        reconf_rep_manager = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 5,
                    "performAmount": 1,
                    "vp": "RepetitionManager",
                    "description":{
                        "MaxFailedTasksPerConfiguration": 2,
                        "Instance": {
                            "QuantityBased": {
                                "MaxTasksPerConfiguration": 2,
                                "Type": "quantity_based"
                            }
                        }
                    }
                }
            }
        }

        reconf_transfer_learning = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 2,
                    "performAmount": 1,
                    "vp": "TransferLearning",
                    "description": {}
                }
            }
        }

        reconf_single_optimizer = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 2,
                    "performAmount": 1,
                    "vp": "Optimizer",
                    "identifiers": ["Model_1"],
                    "description": {
                        "Instance": {
                            "RandomSearch": {
                            "SamplingSize": 300,
                            "MultiObjective": True,
                            "Type": "random_search"
                            }
                        }
                    }
                }
            }
        }

        reconf_single_surrogate = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 2,
                    "performAmount": 1,
                    "vp": "Surrogate_0",
                    "identifiers": ["Model_1"],
                    "description": {
                        "Instance": {
                            "ModelMock": {
                                "MultiObjective": True,
                                "Type": "model_mock"
                            }
                        }
                    }
                }
            }
        }

        reconf_model = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 2,
                    "performAmount": 1,
                    "vp": "Model_0",
                    "description": {
                        "MultiObjectiveHandling": {
                                "SurrogateType": {
                                    "Scalar": {}
                                }
                            },
                            "Surrogate": {
                                "ValueTransformers": {
                                    "ValueScalarizator": {
                                        "WeightedSum": {
                                            "Weights": [1, 2],
                                            "Type": "weighted_sum"
                                        }
                                    }
                                },
                                "Instance": {
                                    "MultiArmedBandit": {
                                        "MultiObjective": False,
                                        "CType": "std",
                                        "CFloat": 1.0,
                                        "Parameters": {
                                            "c": "std"
                                        },
                                        "Type": "multi_armed_bandit"
                                    }
                                }
                            },
                            "Optimizer": {
                                "Instance": {
                                    "RandomSearch": {
                                        "SamplingSize": 500,
                                        "MultiObjective": True,
                                        "Type": "random_search"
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
                                "BestMultiPointProposal": {
                                    "NumberOfPoints": 1,
                                    "Type": "best_multi_point"
                                }
                            }
                    }
                }
            }
        }

        reconf_predictor = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 2,
                    "performAmount": 1,
                    "vp": "Predictor",
                    "description": {"WindowSize": 1,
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
                }
            }
        }

        one_min_stop = {"StopCondition": {
                "Instance": {
                    "TimeBasedSC": {
                        "Parameters": {
                            "MaxRunTime": 60,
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
                }
            }
        }

        # Only run using docker!!

        # Change optimizer, validator, surrogate, etc. during experiment - Passed
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_dynamic.json")
        experiment_description = self.base_experiment_description
        
        for reconf_skeleton in [reconf_optimizer, reconf_validator, reconf_surrogate, reconf_rep_manager]:
            experiment_description.update(deepcopy(reconf_skeleton))
            self.execute_experiment(experiment_description, number_of_repetitions=1)
        
        # Change sampling strategy, candidate selector and stop condition during the experiment for all test cases - Passed
        for reconf_skeleton in [reconf_sampling_and_candidate, reconf_stop_condition]:
            for exp_num in [1, 5]:
                self._base_experiment_description, self._base_search_space = \
                    load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_" + str(exp_num) + ".json")
                experiment_description = self.base_experiment_description
                experiment_description.update(deepcopy(reconf_skeleton))
                self.execute_experiment(experiment_description, number_of_repetitions=1)
        
        # Turn of transfer learning, and predictor - Passed
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_0.json")
        experiment_description = self.base_experiment_description
        experiment_description.update(deepcopy(one_min_stop))
        
        for reconf_skeleton in [reconf_transfer_learning, reconf_predictor]:
            experiment_description.update(deepcopy(reconf_skeleton))
            self.execute_experiment(experiment_description, number_of_repetitions=1)
        
        # Change single optimizer
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_8.json")
        experiment_description = self.base_experiment_description
        experiment_description.update(deepcopy(reconf_single_optimizer))
        experiment_description.update(deepcopy(one_min_stop))
        self.execute_experiment(experiment_description, number_of_repetitions=1)
        
        # Change entire model and single surrogate - Passed
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_8.json")
        experiment_description = self.base_experiment_description
        experiment_description.update(deepcopy(one_min_stop))

        for reconf_skeleton in [reconf_model, reconf_single_surrogate]:
            experiment_description.update(deepcopy(reconf_skeleton))
            self.execute_experiment(experiment_description, number_of_repetitions=1)

        return self.counter

    @_benchmarkable
    def dynamic_reconf_scaling_benchmark(self):
        """Benchmark the scaling of the dynamic reconfiguration"""

        config_amount = 100
        exp_rep_amount = 5
        scalings = [1, 10, 20, 40, 50, 60, 80, 100]

        reconf_sampling_strategy = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 1,
                    "performAmount": 1,
                    "vp": "SamplingStrategy",
                    "description": {"Sobol": {"Seed": 1, "Type": "sobol"}}
                }
            }
        }

        reconf_candidate = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 1,
                    "performAmount": 1,
                    "vp": "CandidateSelector",
                    "description": {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}
                }
            }
        }

        reconf_single_surrogate = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 1,
                    "performAmount": 1,
                    "vp": "Surrogate_0",
                    "identifiers": ["Model_1"],
                    "description": {
                        "Instance": {
                            "ModelMock": {
                                "MultiObjective": True,
                                "Type": "model_mock"
                            }
                        }
                    }
                }
            }
        }

        reconf_model = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 1,
                    "performAmount": 1,
                    "vp": "Model",
                    "description": {
                        "Surrogate": {
                            "Instance": {
                                "GaussianProcessRegressor": {
                                    "MultiObjective": True,
                                    "Parameters": {
                                        "n_restarts_optimizer": 2
                                    },
                                    "Type": "sklearn_gaussian_process",
                                    "Class": "sklearn.gaussian_process.GaussianProcessRegressor"
                                }
                            }
                        },
                        "Optimizer": {
                            "Instance": {
                                "MOEA": {
                                    "Generations": 10,
                                    "PopulationSize": 100,
                                    "Algorithms": {
                                        "GACO": {
                                            "MultiObjective": {}
                                        }
                                    },
                                    "Type": "moea"
                                }
                            }
                        },
                        "Validator": {
                            "ExternalValidator": {
                                "QualityValidator": {
                                    "Split": {
                                        "HoldOut": {
                                            "TrainingSet": 0.7
                                        }
                                    },
                                    "QualityThreshold": 0.5,
                                    "Type": "quality_validator"
                                }
                            }
                        },
                        "CandidateSelector": {
                            "BestMultiPointProposal": {
                                "NumberOfPoints": 1,
                                "Type": "best_multi_point"
                            }
                        }
                    }
                }
            }
        }

        reconf_model_multi_surrogates = {
            "Reconfiguration": {
                "AfterXConfigurations": {
                    "amount": 1,
                    "performAmount": 1,
                    "vp": "Model_1",
                    "description": {
                        "MultiObjectiveHandling": {
                            "SurrogateType": {
                                "Portfolio": {}
                            }
                        },
                        "Optimizer": {
                            "Instance": {
                                "RandomSearch": {
                                    "SamplingSize": 500,
                                    "MultiObjective": True,
                                    "Type": "random_search"
                                }
                            }
                        },
                        "Validator": {
                            "ExternalValidator": {
                                "QualityValidator": {
                                    "Split": {
                                        "HoldOut": {
                                            "TrainingSet": 0.5
                                        }
                                    },
                                    "QualityThreshold": -10000,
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
                                    "QualityThreshold": -10000,
                                    "Type": "quality_validator"
                                }
                            }
                        },
                        "CandidateSelector": {
                            "RandomMultiPointProposal": {
                                "NumberOfPoints": 1,
                                "Type": "random_multi_point"
                            }
                        },
                        "Surrogate_0": {
                            "ConfigurationTransformers": {
                                "OrdinalTransformer": {
                                    "SklearnOrdinalEncoder": {
                                        "Type": "sklearn_ordinal_transformer",
                                        "Class": "sklearn.OrdinalEncoder"
                                    }
                                },
                                "NominalTransformer": {
                                    "BinaryEncoder": {
                                        "Type": "binary_transformer",
                                        "Class": "brise.BinaryEncoder"
                                    }
                                },
                                "IntegerTransformer": {
                                    "SklearnIntMinMaxScaler": {
                                        "Type": "sklearn_integer_transformer",
                                        "Class": "sklearn.MinMaxScaler"
                                    }
                                },
                                "FloatTransformer": {
                                    "SklearnFloatMinMaxScaler": {
                                        "Type": "sklearn_float_transformer",
                                        "Class": "sklearn.MinMaxScaler"
                                    }
                                }
                            },
                            "Instance": {
                                "LinearRegression": {
                                    "MultiObjective": False,
                                    "Type": "sklearn_model_wrapper",
                                    "Class": "sklearn.linear_model.LinearRegression"
                                }
                            }
                        },
                        "Surrogate_1": {
                            "ConfigurationTransformers": {
                                "OrdinalTransformer": {
                                    "SklearnOrdinalEncoder": {
                                        "Type": "sklearn_ordinal_transformer",
                                        "Class": "sklearn.OrdinalEncoder"
                                    }
                                },
                                "NominalTransformer": {
                                    "BinaryEncoder": {
                                        "Type": "binary_transformer",
                                        "Class": "brise.BinaryEncoder"
                                    }
                                },
                                "IntegerTransformer": {
                                    "SklearnIntMinMaxScaler": {
                                        "Type": "sklearn_integer_transformer",
                                        "Class": "sklearn.MinMaxScaler"
                                    }
                                },
                                "FloatTransformer": {
                                    "SklearnFloatMinMaxScaler": {
                                        "Type": "sklearn_float_transformer",
                                        "Class": "sklearn.MinMaxScaler"
                                    }
                                }
                            },
                            "Instance": {
                                "GradientBoostingRegressor": {
                                    "MultiObjective": False,
                                    "Parameters": {
                                        "n_estimators": 4
                                    },
                                    "Type": "sklearn_model_wrapper",
                                    "Class": "sklearn.ensemble.GradientBoostingRegressor"
                                }
                            }
                        },
                        "Surrogate_2": {
                            "ConfigurationTransformers": {
                                "OrdinalTransformer": {
                                    "SklearnOrdinalEncoder": {
                                        "Type": "sklearn_ordinal_transformer",
                                        "Class": "sklearn.OrdinalEncoder"
                                    }
                                },
                                "NominalTransformer": {
                                    "BinaryEncoder": {
                                        "Type": "binary_transformer",
                                        "Class": "brise.BinaryEncoder"
                                    }
                                },
                                "IntegerTransformer": {
                                    "SklearnIntMinMaxScaler": {
                                        "Type": "sklearn_integer_transformer",
                                        "Class": "sklearn.MinMaxScaler"
                                    }
                                },
                                "FloatTransformer": {
                                    "SklearnFloatMinMaxScaler": {
                                        "Type": "sklearn_float_transformer",
                                        "Class": "sklearn.MinMaxScaler"
                                    }
                                }
                            },
                            "Instance": {
                                "BayesianRidgeRegression": {
                                    "MultiObjective": False,
                                    "Parameters": {
                                        "max_iter": 10,
                                        "tol": 1.0
                                    },
                                    "Type": "sklearn_bayesian_ridge",
                                    "Class": "sklearn.linear_model.BayesianRidge"
                                }
                            }
                        },
                        "Surrogate_3": {
                            "Instance": {
                                "ModelMock": {
                                    "MultiObjective": True,
                                    "Type": "model_mock"
                                }
                            }
                        }
                    }
                }
            }
        }

        quanity_based_stop = {"StopCondition": {
                "Instance": {
                    "QuantityBasedSC": {
                        "Parameters": {
                            "MaxConfigs": config_amount
                        },
                        "Type": "quantity_based",
                        "Name": "Q"
                    }
                },
                "StopConditionTriggerLogic": {
                    "Expression": "Q",
                    "InspectionParameters": {
                        "RepetitionPeriod": 1,
                        "TimeUnit": "seconds"
                    }
                }
            }
        }

        # Create experiment descriptions #
        # Change sampling strategy and candidiate selector
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_dynamic.json")
        experiment_description_1 = self.base_experiment_description
        experiment_description_1.update(deepcopy(quanity_based_stop))

        # Change single surrogate in multiple models
        self._base_experiment_description, self._base_search_space = \
            load_experiment_setup("./Resources/tests/test_cases_product_configurations/test_case_8.json")
        experiment_description_2 = self.base_experiment_description
        experiment_description_2.update(deepcopy(quanity_based_stop))

        # Data structure to define which descriptions are used to test what scalings
        reconf_data = [(experiment_description_1, [reconf_sampling_strategy, reconf_candidate, reconf_model]),
                       (experiment_description_2, [reconf_single_surrogate, reconf_model_multi_surrogates])]

        for experiment_description, reconf_skeletons in reconf_data:
            for reconf_skeleton in reconf_skeletons:
                for s in scalings:
                    # Update how often the reconfiguration occurs
                    new_amount = int(config_amount / s) if s != 1 else int(config_amount / 2)
                    reconf_skeleton["Reconfiguration"]["AfterXConfigurations"]["amount"] = new_amount
                    reconf_skeleton["Reconfiguration"]["AfterXConfigurations"]["performAmount"] = s
                    
                    experiment_description.update(deepcopy(reconf_skeleton))
                    self.execute_experiment(experiment_description, number_of_repetitions=exp_rep_amount)

        return self.counter


class MainAPIClient:
    class ConsumerThread(Thread):
        """
           This class runs in a separate thread and handles the final and the crash events from the main node,
            connected to the `benchmark_final_queue` and the `benchmark_crash_queue` as a consumer.
            A final event downloads the last dump file and changes main_client.isBusy to False;
            a crash event keeps the reason of the crash in `crash_reason` and changes main_client.isBusy to False.
           """

        def __init__(self, host: str, port: int, main_client, *args, **kwargs):
            super(MainAPIClient.ConsumerThread, self).__init__(*args, **kwargs)

            self._host = host
            self._port = port
            self.connection = pika.BlockingConnection(pika.ConnectionParameters(host=host, port=port))
            self.consume_channel = self.connection.channel()
            self.consume_channel.basic_consume(queue='benchmark_final_queue', auto_ack=False,
                                               on_message_callback=self.final_event)
            self.consume_channel.basic_consume(queue='benchmark_crash_queue', auto_ack=False,
                                               on_message_callback=self.crash_event)
            self._is_interrupted = False
            self.crash_reason: Optional[str] = None  # why the experiment crashed
            self.failure: Optional[Exception] = None  # the exception that ended the thread
            self.main_client = main_client

        def final_event(self, ch: pika.spec.Channel, method: pika.spec.methods, properties: pika.spec.BasicProperties,
                        body: bytes):
            """
            Function for handling a final event that comes from the main node
            :param ch: pika.spec.Channel
            :param method:  pika.spec.Basic.GetOk
            :param properties: pika.spec.BasicProperties
            :param body: result of a configurations in bytes format
            """
            self.main_client.download_latest_dump()
            self.main_client.isBusy = False
            self.consume_channel.basic_ack(delivery_tag=method.delivery_tag)

        def crash_event(self, ch: pika.spec.Channel, method: pika.spec.methods, properties: pika.spec.BasicProperties,
                        body: bytes):
            """
            Function for handling a crash event that comes from the main node: the experiment has no dump to download
            :param ch: pika.spec.Channel
            :param method:  pika.spec.Basic.GetOk
            :param properties: pika.spec.BasicProperties
            :param body: the crash in bytes format, JSON with the experiment's id and the reason
            """
            self.crash_reason = json.loads(body)["reason"]
            self.main_client.isBusy = False
            self.consume_channel.basic_ack(delivery_tag=method.delivery_tag)

        def run(self):
            """
            Point of entry to final event consumer functionality, listening of the queues with final and crash events
            """
            try:
                while self.consume_channel._consumer_infos:
                    self.consume_channel.connection.process_data_events(time_limit=1)  # 1 second
                    if self._is_interrupted:
                        if self.connection.is_open:
                            self.connection.close()
                        break
            except Exception as exception:
                self.failure = exception
                raise
            finally:
                if self.connection.is_open:
                    self.connection.close()

        def stop(self):
            self._is_interrupted = True

    def __init__(self, host_event_service: str, port_event_service: int, dump_storage: str = "./results/serialized"):

        self.logger = logging.getLogger(__name__)
        self.dump_storage = dump_storage

        self.connection = pika.BlockingConnection(
            pika.ConnectionParameters(host=host_event_service, port=port_event_service))

        self.channel = self.connection.channel()

        self.channel.basic_consume(
            queue="main_responses",
            on_message_callback=self.on_response,
            auto_ack=True)
        self.customer_thread = self.ConsumerThread('localhost', 49153, self)
        self.customer_thread.start()
        self.response = None
        self.corr_id = None
        # pika's BlockingConnection is not thread-safe: the main thread (via
        # perform_experiment) and the ConsumerThread (via final_event ->
        # download_latest_dump) both call() into this same connection, so every
        # round-trip must be serialized.
        self._rpc_lock = Lock()

    def on_response(self, ch: pika.spec.Channel, method: pika.spec.methods, properties: pika.spec.BasicProperties,
                    body: bytes):
        """
        Call back function for RPC `call` function
        :param ch: pika.spec.Channel
        :param method:  pika.spec.Basic.GetOk
        :param properties: pika.spec.BasicProperties
        :param body: result of a configurations in bytes format
        """
        if self.corr_id == properties.correlation_id:
            self.response = json.loads(body)

    def call(self, action: str, param: str = "") -> dict:
        """
        RPC function
        :param action: action on the main node:
            - start: to start the main script
            - status: to get the status of the main process
            - stop: to stop the main script
            - download_dump: to download dump file
        :param param: body for a specific action. See details in specific action in main_node/api-supreme.py
        """
        with self._rpc_lock:
            self.response = None
            self.corr_id = str(uuid.uuid4())

            self.channel.basic_publish(
                exchange='',
                routing_key=f'main_{action}_queue',
                properties=pika.BasicProperties(
                    reply_to="main_responses",
                    correlation_id=self.corr_id,
                    headers={'body_type': 'pickle'}
                ),
                body=param)

            while self.response is None:
                self.connection.process_data_events()
            return self.response

    def update_status(self):
        status_report = self.call("status")
        self.isBusy = status_report['MAIN_PROCESS']['main process']
        return status_report

    def start_main(self, experiment_description: dict, search_space: SearchSpace):
        data = pickle.dumps(experiment_description)
        response = self.call("start", param=data)

        return response

    def stop_main(self):
        return self.call("stop")

    def stop_client(self):
        self.customer_thread.stop()

    def download_latest_dump(self, *args, **kwargs):
        if not os.path.exists(self.dump_storage):
            os.makedirs(self.dump_storage)
        param = {'format': 'pkl'}
        response = self.call("download_dump", json.dumps(param))
        if response["status"] == "ok":
            # Parsing the name of stored dump in main-node
            file_name = response["file_name"]
            file_name = file_name[file_name[:file_name.rfind(".")].rfind("/") + 1:]
            body = base64.b64decode(response["body"])
            # Unique name for a dump
            full_file_name = self.dump_storage + file_name
            backup_counter = 0
            while os.path.exists(full_file_name):
                file_name = file_name[file_name[:file_name.rfind(".")].rfind("/") + 1:] \
                    + "({0})".format(backup_counter) + file_name[file_name.rfind("."):]
                full_file_name = self.dump_storage + file_name
                backup_counter += 1

            # Store the Experiment dump
            with open(full_file_name, 'wb') as f:
                f.write(body)
        else:
            self.logger.error(response["status"])

        self.update_status()

    # --- General methods ---
    def perform_experiment(self, experiment_description: dict = None, search_space: SearchSpace = None,
                           wait_for_results: Union[bool, float] = 20 * 60):
        """
        Send the Experiment Description to the Main node and start the Experiment.

        :param experiment_description: Dict. Experiment Description that will be sent to the Main node.

        :param search_space: SearchSpace object. Information about search space that will be sent to the Main node.

        :param wait_for_results: If ``False`` - client will only send an Experiment Description and return response with
                                the Main node status.

                                If ``True`` was specified - client will wait until the end of the Experiment.

                                If numeric value were specified - client will wait specified amount of time (in
                                seconds), after elapsing - ``main_stop`` command will be sent to terminate the Main node.

        :return: (bool) False if unable to execute experiment or execution failed (because of the Timeout).
                        True if experiment was executed properly or in case of async execution - experiment was accepted.
        :raises RuntimeError: if the consumer thread of the final events ends while the experiment is awaited (for example,
                        when the dump cannot be stored); the exception that ended the thread is its cause.
                        Also if the experiment crashed; the message has the reason of the crash and no dump is stored.
        """
        self.update_status()
        if self.isBusy:
            self.logger.error("Unable to perform an experiment, Main node is currently running an Experiment.")
            return False

        self.logger.info("Performing the Experiment: \n%s" % experiment_description)
        self.customer_thread.crash_reason = None
        self.start_main(experiment_description, search_space)
        self.update_status()
        if type(wait_for_results) is bool and wait_for_results is False:
            if self.isBusy:
                self.logger.info("Experiment is running in async mode.")
                return True
            else:
                self.logger.error("Experiment is not running in async mode.")
                return False

        starting_time = datetime.datetime.now()

        while self.isBusy:  # will be changed in a callback for "final" event - download_latest_dump, or "crash" event.
            if not self.customer_thread.is_alive():
                raise RuntimeError("The consumer of the final events has stopped, the dump of the experiment is not "
                                   "downloaded.") from self.customer_thread.failure
            if bool is not type(wait_for_results):
                if (datetime.datetime.now() - starting_time).seconds > wait_for_results:
                    self.logger.error("Unable to finish Experiment in time. Terminating.")
                    self.stop_main()
                    return False
            time.sleep(0.1)
        if self.customer_thread.crash_reason is not None:
            raise RuntimeError(f"The experiment crashed: {self.customer_thread.crash_reason}")
        return True
