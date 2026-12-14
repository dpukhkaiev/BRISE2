import pytest
import time
import json
import copy

from configuration_selection.sampling.mersenne_twister import MersenneTwister
from configuration_selection.sampling.sobol_sequence import SobolSequence
from configuration_selection.model.candidate_selector.best_multi_point import BestMultiPoint
from configuration_selection.model.candidate_selector.random_multi_point import RandomMultiPoint
from configuration_selection.model.optimizer.random_search import RandomSearch
from repeater.repeater_selector import RepeaterOrchestration

from reconfiguration.reconfiguration_module import ReconfigurationModule


class TestReconfigurationModuleRequests:

    def test_invalid_change_variant(self, reconf_module:ReconfigurationModule):
        """Test that unknwon variability points raise a ValueError"""
        with pytest.raises(ValueError):
            reconf_module.change_variant("UnkownVP", {})

    def test_change_values(self, reconf_module:ReconfigurationModule, cs):
        """Test that the `change_attributes` method works correctly"""

        assert cs.predictor.window_size == 1.0

        # Change
        new_size = 0.5
        reconf_module.change_attributes("Predictor", {"WindowSize": new_size})
        reconf_module.check_for_reconfiguration()

        # Assert that the change was correct
        assert cs.predictor.window_size == new_size
        assert reconf_module._new_experiment_description["ConfigurationSelection"]["Predictor"]["WindowSize"] == new_size

        # Change via "multiple" wrapper
        new_size = 0.8
        reconf_module.change_multiple_attributes([{"vp": "Predictor", "new_attributes": {"WindowSize": new_size}}])
        reconf_module.check_for_reconfiguration()

        # Assert that the change was correct
        assert cs.predictor.window_size == new_size
        assert reconf_module._new_experiment_description["ConfigurationSelection"]["Predictor"]["WindowSize"] == new_size

    def test_request_change_method(self, reconf_module:ReconfigurationModule, cs):
        """Test the callback for the queue"""
        model = list(cs.predictor.mapping_region_model.values())[0]

        # 1) Test the redirect to change_variant
        event = {
            "type": "variant",
            "data": {
                "vp": "CandidateSelector",
                "new_feature": self._random_candidate_selector()
            }
        }
        reconf_module.request_change(None, None, None, json.dumps(event).encode())
        assert reconf_module.check_for_reconfiguration() is True

        assert isinstance(model.candidate_selector, RandomMultiPoint)

        # 2) Test redirection to change_attributes
        event = {
            "type": "attributes",
            "data": {
                "vp": "Predictor",
                "new_attributes": {"WindowSize": 0.9}
            }
        }
        reconf_module.request_change(None, None, None, json.dumps(event).encode())
        assert reconf_module.check_for_reconfiguration() is True

        assert cs.predictor.window_size == 0.9

        # 3) Test invalid event type
        event_invalid = {
            "type": "unknown",
            "data": {}
        }

        with pytest.raises(ValueError):
            reconf_module.request_change(None, None, None, json.dumps(event_invalid).encode())
        assert reconf_module.check_for_reconfiguration() is False

        # 4) Test change multiple variants/attributes
        event_candidate = {
            "type": "variant",
            "data": {
                "vp": "CandidateSelector",
                "new_feature": self._best_candidate_selector()
            }
        }

        event_attributes = {
            "type": "attributes",
            "data": {
                "vp": "Predictor",
                "new_attributes": {"WindowSize": 0.7}
            }
        }

        reconf_module.request_change(None, None, None, json.dumps([event_candidate, event_attributes]).encode())
        assert reconf_module.check_for_reconfiguration() is True

        assert isinstance(model.candidate_selector, BestMultiPoint)
        assert cs.predictor.window_size == 0.7

    def test_change_variants(self, reconf_module:ReconfigurationModule, cs):
        """Test that the change_variants method process data correctly"""
        model = list(cs.predictor.mapping_region_model.values())[0]
        optimizer_desc = {"Instance": { "RandomSearch": {
            "SamplingSize": 96,
            "MultiObjective": False,
            "Type": "random_search"
        }}}
        reconf_module.change_variants([{"vp": "SamplingStrategy", "new_feature": self._mersenne_twister()},
                                       {"vp": "Optimizer", "new_feature": optimizer_desc, "parent_nodes": ["Model"]}])
        assert reconf_module.check_for_reconfiguration() is True

        assert isinstance(self._sampler(cs), MersenneTwister)
        optimizer = model.mapping_optimizer_objective.popitem()[0]
        assert isinstance(optimizer, RandomSearch)
        assert optimizer.sampling_size == 96

    ### The request life cycle ###

    @staticmethod
    def _mersenne_twister():
        return {"MersenneTwister": {"Seed": 1, "Type": "mersenne_twister"}}

    @staticmethod
    def _random_candidate_selector():
        return {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}

    @staticmethod
    def _best_candidate_selector():
        return {"BestMultiPointProposal": {"NumberOfPoints": 1, "Type": "best_multi_point"}}

    @staticmethod
    def _sampler(cs):
        samplers = list(cs.predictor.mapping_region_sampling_strategy.values())
        assert len(samplers) == 1
        return samplers[0]

    def test_reconfiguration_applies_only_the_requests_made_since_the_previous_one(self, reconf_module:ReconfigurationModule, cs):
        """Test that a request of an earlier reconfiguration is not applied again"""

        reconf_module.change_variant("SamplingStrategy", self._mersenne_twister())
        reconf_module.check_for_reconfiguration()
        sampler = self._sampler(cs)
        assert isinstance(sampler, MersenneTwister)

        reconf_module.change_variant("CandidateSelector", self._random_candidate_selector())
        reconf_module.check_for_reconfiguration()

        # A rebuilt sampler would restart its sequence
        assert self._sampler(cs) is sampler

    def test_requests_for_one_variability_point_of_different_models_change_each_model(self, make_reconf_module):
        """Test that every model gets the change that was requested for it"""
        reconf_module, cs = make_reconf_module(12)

        # Both models start with a best selector
        reconf_module.change_variant("CandidateSelector", self._random_candidate_selector(), ["Model_0"])
        reconf_module.change_variant("CandidateSelector", self._best_candidate_selector(), ["Model_1"])
        reconf_module.check_for_reconfiguration()

        assert len(cs.predictor.mapping_region_model) == 3
        for model in cs.predictor.mapping_region_model.values():
            if model.model_name == "Model_0":
                assert isinstance(model.candidate_selector, RandomMultiPoint)
            else:
                assert isinstance(model.candidate_selector, BestMultiPoint)

        expected_desc = copy.deepcopy(reconf_module.experiment.description)
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_0"]["CandidateSelector"] = self._random_candidate_selector()
        expected_desc["ConfigurationSelection"]["Predictor"]["Model_1"]["CandidateSelector"] = self._best_candidate_selector()
        assert reconf_module._new_experiment_description == expected_desc

    def test_request_for_all_models_and_one_for_a_single_model_are_both_applied_in_the_order_requested(self, make_reconf_module):
        """Test that the request for a single model, made last, wins on that model and the first still reaches the others"""
        reconf_module, cs = make_reconf_module(12)

        reconf_module.change_variant("CandidateSelector", self._random_candidate_selector())
        reconf_module.change_variant("CandidateSelector", self._best_candidate_selector(), ["Model_1"])
        reconf_module.check_for_reconfiguration()

        assert len(cs.predictor.mapping_region_model) == 3
        for model in cs.predictor.mapping_region_model.values():
            if model.model_name == "Model_1":
                assert isinstance(model.candidate_selector, BestMultiPoint)
            else:
                assert isinstance(model.candidate_selector, RandomMultiPoint)

    def test_request_for_a_variability_point_without_an_effector_is_rejected_when_it_is_made(self, reconf_module:ReconfigurationModule, cs):
        """Test that the rejection leaves the description as it was and the module accepts the next request"""
        description_before = copy.deepcopy(reconf_module._new_experiment_description)

        # `Validator` is in the description, but only `Predictor` has an effector for attributes
        with pytest.raises(ValueError):
            reconf_module.change_attributes("Validator", {"Anything": 1})

        assert reconf_module._new_experiment_description == description_before

        reconf_module.change_attributes("Predictor", {"WindowSize": 0.5})
        reconf_module.check_for_reconfiguration()
        assert cs.predictor.window_size == 0.5

    def test_rejected_request_drops_the_whole_batch(self, reconf_module:ReconfigurationModule, cs):
        """Test that the valid requests of a batch are dropped with the rejected one, and nothing is left pending"""
        sampler = self._sampler(cs)
        description_before = copy.deepcopy(reconf_module._new_experiment_description)

        with pytest.raises(ValueError):
            with reconf_module.batch():
                reconf_module.change_variant("SamplingStrategy", self._mersenne_twister())
                reconf_module.change_variant("NoSuchVP", {})

        assert reconf_module._new_experiment_description == description_before

        # Nothing is pending: no wait, no change
        start_time = time.time()
        assert reconf_module.check_for_reconfiguration() is False
        assert time.time() - start_time < 1
        assert self._sampler(cs) is sampler

    def test_wrapper_with_a_request_without_a_required_key_raises_and_makes_none_of_its_requests(self, reconf_module:ReconfigurationModule, cs):
        """Test that the wrapper raises for the request without `new_feature` and does not make the valid one"""
        sampler = self._sampler(cs)
        description_before = copy.deepcopy(reconf_module._new_experiment_description)

        with pytest.raises(ValueError) as error:
            reconf_module.change_variants([{"vp": "SamplingStrategy", "new_feature": self._mersenne_twister()},
                                           {"vp": "CandidateSelector"}])

        assert "new_feature" in str(error.value)
        assert reconf_module._new_experiment_description == description_before
        assert reconf_module.check_for_reconfiguration() is False
        assert self._sampler(cs) is sampler

    def test_failed_reconfiguration_raises_and_leaves_the_module_ready_for_the_next_one(self, reconf_module:ReconfigurationModule, cs):
        """Test that a request whose component cannot be built raises when applied and is not applied again"""
        model = list(cs.predictor.mapping_region_model.values())[0]

        # The sampling strategy takes exactly one feature
        two_samplers = {**self._mersenne_twister(), "Sobol": {"Seed": 1, "Type": "sobol"}}
        reconf_module.change_variant("SamplingStrategy", two_samplers)
        with pytest.raises(AssertionError):
            reconf_module.check_for_reconfiguration()

        assert reconf_module.check_for_reconfiguration() is False

        # The next request is accepted and applied, without the failed one
        reconf_module.change_variant("CandidateSelector", self._random_candidate_selector())
        reconf_module.check_for_reconfiguration()
        assert isinstance(model.candidate_selector, RandomMultiPoint)

    def test_request_with_parent_nodes_that_match_no_effector_is_rejected_when_it_is_made(self, reconf_module:ReconfigurationModule, cs):
        """Test that parent nodes that are in the description, but are no identifiers of an effector, reject the request"""
        sampler = self._sampler(cs)
        description_before = copy.deepcopy(reconf_module._new_experiment_description)

        with pytest.raises(ValueError):
            reconf_module.change_variant("SamplingStrategy", self._mersenne_twister(), ["ConfigurationSelection"])

        assert reconf_module._new_experiment_description == description_before
        assert reconf_module.check_for_reconfiguration() is False
        assert self._sampler(cs) is sampler

    def test_request_reaches_a_full_description_component_only_when_it_is_applied(self, reconf_module:ReconfigurationModule):
        """Test that a request that is not applied yet does not change the description the repeater holds"""
        experiment = reconf_module.experiment
        rep_manager = RepeaterOrchestration(experiment_id=experiment.unique_id, effector_registry=reconf_module.executor.registry, experiment=experiment)

        def repetition_manager(max_tasks: int):
            return {"MaxFailedTasksPerConfiguration": 1,
                    "Instance": {"QuantityBased": {"MaxTasksPerConfiguration": max_tasks, "Type": "quantity_based"}}}

        reconf_module.change_variant("RepetitionManager", repetition_manager(7))
        reconf_module.check_for_reconfiguration()
        held_description = copy.deepcopy(rep_manager.experiment_description)
        assert held_description["RepetitionManager"] == repetition_manager(7)

        reconf_module.change_variant("RepetitionManager", repetition_manager(5))

        assert rep_manager.experiment_description == held_description

    def test_open_batch_is_invisible_to_other_callers(self, reconf_module:ReconfigurationModule, cs):
        """Test that a check for a reconfiguration inside a batch applies nothing, and applies the batch after it"""
        assert isinstance(self._sampler(cs), SobolSequence)

        with reconf_module.batch():
            reconf_module.change_variant("SamplingStrategy", self._mersenne_twister())

            assert reconf_module.check_for_reconfiguration() is False
            assert isinstance(self._sampler(cs), SobolSequence)

        assert reconf_module.check_for_reconfiguration() is True
        assert isinstance(self._sampler(cs), MersenneTwister)

    def test_request_is_accepted_while_a_closed_batch_waits_to_be_applied(self, reconf_module:ReconfigurationModule, cs):
        """Test that two requests made one after the other, without an apply in between, are applied together"""
        model = list(cs.predictor.mapping_region_model.values())[0]

        reconf_module.change_variant("SamplingStrategy", self._mersenne_twister())
        reconf_module.change_variant("CandidateSelector", self._random_candidate_selector())

        assert reconf_module.check_for_reconfiguration() is True
        assert isinstance(self._sampler(cs), MersenneTwister)
        assert isinstance(model.candidate_selector, RandomMultiPoint)

    def test_rejected_request_leaves_an_earlier_pending_request_untouched(self, reconf_module:ReconfigurationModule, cs):
        """Test that a request outside a batch that is rejected does not drop the request made before it"""

        reconf_module.change_variant("SamplingStrategy", self._mersenne_twister())
        description_after_first = copy.deepcopy(reconf_module._new_experiment_description)

        with pytest.raises(ValueError):
            reconf_module.change_variant("NoSuchVP", {})

        assert reconf_module._new_experiment_description == description_after_first

        assert reconf_module.check_for_reconfiguration() is True
        assert isinstance(self._sampler(cs), MersenneTwister)

    def test_message_with_a_list_of_events_is_applied_together(self, reconf_module:ReconfigurationModule, cs):
        """Test that all events of a list are applied by one check"""
        model = list(cs.predictor.mapping_region_model.values())[0]
        events = [{"type": "variant", "data": {"vp": "SamplingStrategy", "new_feature": self._mersenne_twister()}},
                  {"type": "variant", "data": {"vp": "CandidateSelector", "new_feature": self._random_candidate_selector()}}]

        reconf_module.request_change(None, None, None, json.dumps(events).encode())

        assert reconf_module.check_for_reconfiguration() is True
        assert isinstance(self._sampler(cs), MersenneTwister)
        assert isinstance(model.candidate_selector, RandomMultiPoint)
