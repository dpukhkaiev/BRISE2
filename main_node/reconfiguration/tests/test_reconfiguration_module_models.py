import copy

from configuration_selection.model.optimizer.moea import MOEA
from configuration_selection.model.optimizer.random_search import RandomSearch
from configuration_selection.model.candidate_selector.best_multi_point import BestMultiPoint
from configuration_selection.model.candidate_selector.random_multi_point import RandomMultiPoint


class TestReconfigurationModuleModels:

    def test_change_single_model(self, make_reconf_module):
        """Test to change a single model"""
        reconf_module, cs = make_reconf_module(8)
        
        assert len(cs.predictor.mapping_region_model) == 3

        # Model 0 has best multi point as candidate selector other model has random
        assert any([isinstance(model.candidate_selector, BestMultiPoint) for model in cs.predictor.mapping_region_model.values()])
        assert any([isinstance(model.candidate_selector, RandomMultiPoint) for model in cs.predictor.mapping_region_model.values()])

        # Change Model 1
        desc = {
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
        reconf_module.change_variant("Model_1", desc)
        reconf_module.check_for_reconfiguration()

        # Assert that the change worked
        assert len(cs.predictor.mapping_region_model) == 3
        assert all([isinstance(model.candidate_selector, BestMultiPoint) for model in cs.predictor.mapping_region_model.values()])

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_1"] = desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_single_optimizer(self, make_reconf_module):
        """Test to change a single optimizer"""
        reconf_module, cs = make_reconf_module(3)

        # Assert that config was loaded correctly
        assert len(cs.predictor.mapping_region_model) == 1
        
        model = cs.predictor.mapping_region_model.popitem()[1]
        assert len(model.mapping_optimizer_objective) == 5
        
        assert all([isinstance(optimizer, MOEA) for optimizer in list(model.mapping_optimizer_objective.keys())])
        
        # Change
        optimizer_desc = {"Instance": {
                        "RandomSearch": {
                            "SamplingSize": 500,
                            "MultiObjective": True,
                            "Type": "random_search"
                        }
                    }}
        reconf_module.change_variant("Optimizer_0", optimizer_desc)
        reconf_module.check_for_reconfiguration()

        # Assert that the change worked
        assert len(model.mapping_optimizer_objective) == 5

        moea_count = 0
        random_count = 0
        for optimizer in list(model.mapping_optimizer_objective.keys()):
            if isinstance(optimizer, MOEA):
                moea_count += 1
                continue

            if isinstance(optimizer, RandomSearch):
                random_count += 1

        assert moea_count == 4
        assert random_count == 1

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model"]["Optimizer_0"] = optimizer_desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_single_surrogate_on_multiple_models(self, make_reconf_module):
        """Test to change a single surrogate on a experiment with multiple models"""
        reconf_module, cs = make_reconf_module(8)

        # Assert that config was loaded correctly
        assert len(cs.predictor.mapping_region_model) == 3
        model_ones = [model for model in cs.predictor.mapping_region_model.values() if model.model_name == "Model_1"]
        assert len(model_ones) == 2

        surrogate_types = ["LinearRegression", "GradientBoostingRegressor", "BayesianRidgeRegression", "GaussianProcessRegressor"]
        for model in model_ones:
            for s in list(model.mapping_surrogate_objective.keys()):
                assert s.feature_name in surrogate_types
        
        # Change
        surrogate_desc = {"Instance": {"ModelMock": {
                            "MultiObjective": True,
                            "Type": "model_mock"
                        }
                    }}
        reconf_module.change_variant("Surrogate_0", surrogate_desc, ["Model_1"])
        reconf_module.check_for_reconfiguration()
        
        # Assert that change was correct
        surrogate_types = ["ModelMock", "GradientBoostingRegressor", "BayesianRidgeRegression",  "GaussianProcessRegressor"] # No LinearRegression any more
        for model in model_ones:
            for s in list(model.mapping_surrogate_objective.keys()):
                assert s.feature_name in surrogate_types

        # Assert that model was changed correctly
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_1"]["Surrogate_0"] = surrogate_desc
        assert reconf_module._new_experiment_description == expected_desc

    def test_change_component_on_multiple_models(self, make_reconf_module):
        reconf_module, cs = make_reconf_module(12)
        
        assert len(cs.predictor.mapping_region_model) == 3
        assert all([isinstance(model.candidate_selector, BestMultiPoint) for model in cs.predictor.mapping_region_model.values()])

        # Case 1: Change of all models
        candidate_selector_desc_1 = {"RandomMultiPointProposal": {
                        "NumberOfPoints": 1,
                        "Type": "random_multi_point"
                    }}
        reconf_module.change_variant("CandidateSelector", candidate_selector_desc_1)
        reconf_module.check_for_reconfiguration()

        assert all([isinstance(model.candidate_selector, RandomMultiPoint) for model in cs.predictor.mapping_region_model.values()])

        # Assert that the internal model is correct
        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_0"]["CandidateSelector"] = candidate_selector_desc_1
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_1"]["CandidateSelector"] = candidate_selector_desc_1
        assert reconf_module._new_experiment_description == expected_desc

        # Case 2: Change of one model
        candidate_selector_desc_2 = {"BestMultiPointProposal": {
                        "NumberOfPoints": 1,
                        "Type": "best_multi_point"
                    }}
        reconf_module.change_variant("CandidateSelector", candidate_selector_desc_2, ["Model_1"])
        reconf_module.check_for_reconfiguration()

        assert any([isinstance(model.candidate_selector, BestMultiPoint) for model in cs.predictor.mapping_region_model.values()])
        assert any([isinstance(model.candidate_selector, RandomMultiPoint) for model in cs.predictor.mapping_region_model.values()])

        # Assert that the internal model is correct
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_1"]["CandidateSelector"] = candidate_selector_desc_2
        assert reconf_module._new_experiment_description == expected_desc

    def test_cleanup_surrogates_and_optimizers_on_reconf(self, make_reconf_module):
        """Test that the cleanup process for optimizers and surrogates is working"""
        reconf_module, cs = make_reconf_module(5)

        # Assert that config was loaded correctly
        assert len(cs.predictor.mapping_region_model) == 1
        
        model = self.__get_first_elem(cs.predictor.mapping_region_model)
        assert len(model.mapping_surrogate_objective) == 11
        assert len(model.mapping_optimizer_objective) == 1

        # Assert that internal maps are correctly
        assert len(model._surrogate_map) == 5
        assert len(model._optimizer_map) == 1

        assert list(model._surrogate_map.keys()) == ["Surrogate_" + str(i) for i in range(5)]
        assert list(model._optimizer_map.keys()) == ["Optimizer"]

        old_surrogate_map = copy.copy(model._surrogate_map)
        old_optimizer_map = copy.copy(model._optimizer_map)

        old_optimizer = old_optimizer_map["Optimizer"][0]

        for key, surrogates in model._surrogate_map.items():
            assert len(surrogates) == 3 if key == "Surrogate_0" else 2

        # Change
        surrogate_desc = {
            "Instance": {
                "ModelMock": {
                    "MultiObjective": True,
                    "Type": "model_mock"
                }
            }
        }

        optimizer_desc = {
            "Instance": {
                "RandomSearch": {
                    "SamplingSize": 96,
                    "MultiObjective": False,
                    "Type": "random_search"
                }
            }
        }

        reconf_module.change_variant("Surrogate_1", surrogate_desc)
        reconf_module.change_variant("Optimizer", optimizer_desc)
        reconf_module.check_for_reconfiguration()

        # Assert old surrogates/optimizers were deleted and maps are correct
        assert len(model._optimizer_map) == 1
        assert old_optimizer_map != model._optimizer_map
        assert old_optimizer != model._optimizer_map["Optimizer"][0]
        assert all([o != old_optimizer for o in model.mapping_optimizer_objective.keys()])

        assert len(model._surrogate_map) == 5
        for key, surrogates in model._surrogate_map.items():
            assert len(surrogates) == 3 if key == "Surrogate_0" or key == "Surrogate_1" else 2

            if key == "Surrogate_1":
                assert surrogates != old_surrogate_map[key]
                continue

            assert surrogates == old_surrogate_map[key]
        assert all([s not in old_surrogate_map["Surrogate_1"] for s in model.mapping_surrogate_objective.keys()])

    ## Helper
    def __get_first_elem(self, map):
        if len(map) == 0:
            return None
        
        return map[list(map.keys())[0]]
