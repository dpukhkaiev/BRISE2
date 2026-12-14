import random
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pygmo as pg
from configuration_selection.configuration_selection import ConfigurationSelection
from reconfiguration.reconfiguration_module import ReconfigurationModule
from configuration_selection.model.surrogate.tree_parzen_estimator import TreeParzenEstimator
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from default_config_handler.default_configuration_handler_orchestrator import DefaultConfigHandlerOrchestrator
from core_entities.experiment import Experiment
from core_entities.configuration import Configuration
from core_entities.objectives import Criterion, Objectives
from core_entities.search_space import get_search_space_record
from tools.restore_db import RestoreDB

rdb = RestoreDB()


class TestConfigurationSelection:

    def test_0(self, get_experiment, get_workers, get_configurations_2_float):
        """
        ['2 float', 'flat', 'so', 'mo.none', 'tpe', 'surr.vt.none', 'surr.ct',
        'optimizer.moea', 'opt.vt', 'opt.ct', 'validator.none', 'cs.best',
        'ted.quantity', 'mr.dynamic', 'mtl.oldnewratio', 'mtl.onlybest',
        'sc.bad', 'rm.quality', 'dch.random', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(0)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_2_float[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        assert isinstance(list(list(cs.predictor.mapping_region_model.values())[0].mapping_surrogate_objective.keys())[
                              0], TreeParzenEstimator)
        configs = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_2_float[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # Scalar
        assert isinstance(list(list(cs.predictor.mapping_region_model.values())[0].mapping_surrogate_objective.keys())[
                              0].surrogate_instance, GaussianProcessRegressor)
        experiment.dump("Results")

    def test_1(self, get_experiment, get_workers, get_configurations_float_nom):
        """
        ['1 float 1 nom', 'flat', '2-mo', 'scalar', 'sklearn', 'surr.vt', 'surr.ct',
        'optimizer.moea', 'opt.vt.none', 'opt.ct', 'validator.quality', 'validator.internal.none' 'cs.random',
        'ted.none', 'mr.none', 'mtl.none', 'sc.time', 'rm.experiment_aware', 'dch.none', 'ss.mersenne']
        """
        experiment_description, search_space = get_experiment(1)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            # Update to 2-Objectives
            results = get_configurations_float_nom[i]['Result']
            del results["Y3"]
            del results["Y4"]
            del results["Y5"]
            predicted[0].results = results
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # Scalar
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_2(self, get_experiment, get_workers, get_configurations_all_types):
        """
         ['1 nom 1 float 1 nom 1 int 1 ord', 'hierarchical', '5-mo', 'pure', 'gpr-gpr',
         'surr.vt.none', 'surr.ct',  'optimizer.nsga2-moead', 'opt.ct',, 'opt.vt.none'
         'validator.quality', 'validator.internal.none' , 'cs.random',
         'ted.none', 'mr.none', 'mtl.none', 'sc.guaranteed', 'rm.quality', 'dch.random', 'ss.sobol']
        """
        experiment_description, search_space = get_experiment(2)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        configs_sent = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = get_configurations_all_types[i]['Result']
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            configs_sent = configs_sent + measured
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        assert all([len(c.parameters) == 3 for c in configs]) is True
        assert all([len(c.parameters) == 3 for c in configs_sent]) is True

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # Pure
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_3(self, get_experiment, get_workers, get_configurations_all_types):
        """
         ['1 nom 1 float 1 nom 1 int 1 ord', 'flat', '5-mo', 'compositional', 'tpe', 'tpe', 'tpe', 'tpe', 'tpe',
         'surr.vt.none', 'surr.ct', 'optimizer.gaco', 'optimizer.gaco', 'optimizer.gaco',
         'optimizer.gaco', 'optimizer.gaco', 'opt.vt', 'opt.ct','validator.mock', 'validator.internal.none',
         'cs.best', 'ted.none', 'mr.none', 'mtl.none', 'sc.bad', 'rm.experiment_aware', 'dch.none', 'ss.mersenne']
        """
        experiment_description, search_space = get_experiment(3)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        configs_sent = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = get_configurations_all_types[i]['Result']
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            configs_sent = configs_sent + measured
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        assert all([len(c.parameters) == 3 for c in configs]) is True  # the 3 active ones of the 5 parameters
        assert all([len(c.parameters) == 3 for c in configs_sent]) is True

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 5  # Compositional
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_4(self, get_experiment, get_workers, get_configurations_float_nom):
        """
        ['1 float 1 nom', 'flat', 'so', 'mo.none', 'brr', 'surr.vt.none', 'surr.ct',
        'optimizer.gaco', 'opt.vt.none', 'opt.ct', 'validator.quality', 'validator.internal.none', 'cs.best',
        'ted.quantity', 'mr.none', 'mtl.fsl', 'sc.fsl', 'rm.experiment_aware', 'dch.none', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(4)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_float_nom[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(0, 9):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_float_nom[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.TRANSFERRED]
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = {"Y1": get_configurations_float_nom[10]['Result']["Y1"]}
        predicted[0].results = results
        predicted[0].status['enabled'] = True
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        configs = configs + predicted
        assert len(configs) == 10
        configuration_transfer = cs.transfer_learning_orchestrator.transfer_submodules["Configuration_transfer"]
        banned = cs.transfer_learning_orchestrator.ted_module.banned_experiments
        transferred = sum(c.type is Configuration.Type.TRANSFERRED for c in configs)
        assert configuration_transfer.has_fired
        assert transferred == 1 or len(banned) > 0
        experiment.add_configuration(predicted[0])
        experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        experiment.dump("Results")

    def test_5(self, get_experiment, get_workers, get_configurations_2_float):
        """
        ['2 float', 'flat', '2-mo', 'dynamic', 'gpr', 'sklearn', 'sklearn', 'sklearn', 'sklearn', 'surr.vt.none',
        'surr.ct.none', 'optimizer.moead', 'opt.vt.none', 'opt.ct', 'validator.quality', 'validator.internal',
         'cs.random', 'ted.none', 'mr.none', 'mtl.none',
        'sc.time', 'rm.experiment_aware', 'dch.random', 'ss.mersenne']
        """
        experiment_description, search_space = get_experiment(5)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = get_configurations_2_float[10]['Result']
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        experiment.evaluated_configurations.append(default_configuration)
        experiment.measured_configurations.append(default_configuration)

        configs = []
        configs_sent = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = get_configurations_2_float[i]['Result']
            del results["Y3"]
            del results["Y4"]
            del results["Y5"]
            predicted[0].results = results
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            configs_sent = configs_sent + measured
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 11  # DynamicCompositional
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])


    def test_6(self, get_experiment, get_workers, get_configurations_float_nom):
        """
         ['1 float 1 nom', 'flat', '5-mo', 'pf', 'gpr', 'lr', 'surr.vt.none',
         'surr.ct', 'optimizer.random', 'opt.vt.none', 'opt.ct','validator.quality', 'validator.internal',
         'cs.random', 'ted.none', 'mr.none', 'mtl.none', 'sc.guaranteed', 'rm.quality', 'dch.none', 'ss.mersenne']
        """
        experiment_description, search_space = get_experiment(6)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = get_configurations_float_nom[i]['Result']
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i+1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])


        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 11  # Portfolio 5 Obj 2 Surr 1 MO 10 + 1
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_7(self, get_experiment, get_workers, get_configurations_2_float):
        """
         ['2 float', 'flat', '5-mo', 'pure', 'sklearn', 'surr.vt.none', 'surr.ct', 'optimizer.nsga2', 'opt.ct',
         'validator.quality', 'validator.internal.none','cs.random', 'ted.none', 'mr.none', 'mtl.none',
         'sc.guaranteed', 'rm.experiment_aware', 'dch.random', 'ss.sobol']
        """
        experiment_description, search_space = get_experiment(7)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = get_configurations_2_float[10]['Result']
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.evaluated_configurations.append(default_configuration)
        experiment.measured_configurations.append(default_configuration)

        configs = []
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = get_configurations_2_float[i]['Result']
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i+1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])


        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # Pure
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_8(self, get_experiment, get_workers, get_configurations_all_types):
        """
         ['1 nom 1 float 1 nom 1 int 1 ord', 'hierarchical', '2-mo', 'scalar-pf', 'mab', 'lr-gbr-brr-gpr',
         'surr.vt', 'surr.ct', 'optimizer.random', 'opt.vt.none', 'opt.ct.none',
         'validator.mock-q', 'validator.internal.none-y', 'cs.best', 'ted.none',
         'mr.none', 'mtl.none', 'sc.time', 'rm.quality', 'dch.none', 'ss.sobol']
        """
        experiment_description, search_space = get_experiment(8)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # Scalar
        second_region = list(cs.predictor.mapping_region_model.keys())[1]
        assert len(cs.predictor.mapping_region_model[second_region].mapping_surrogate_objective) == 9  # PF 2 Obj 4 Surr 1 MO

        configs = []
        for i in range(20):
            predicted, _ = cs.send_new_configurations_to_measure("", "", "", get_workers)
            measured = get_configurations_all_types[i]['Result']
            predicted[0].results = {"Y1": measured["Y1"], "Y2": measured["Y2"]}
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        assert all([len(c.parameters) == 3 for c in configs]) is True
        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_9(self, get_experiment, get_workers, get_configurations_float_nom):
        """
        ['1 float 1 nom', 'flat', 'so', 'mo.none', 'mock', 'surr.vt.none', 'surr.ct.none',
        'optimizer.gaco', 'opt.vt.none', 'opt.ct',  'validator.mock', 'validator.internal.none', cs.random',
        'ted.quantity', 'mr.fsl', 'mtl.oldnewratio-shuffle', 'sc.fsl', 'rm.quality', 'dch.random', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(9)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_float_nom[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(12):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            assert len(predicted) == 1
            results = {"Y1": get_configurations_float_nom[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        model_transfer = cs.transfer_learning_orchestrator.transfer_submodules["Model_transfer"]
        assert model_transfer.was_model_transferred
        experiment.dump("Results")

    def test_10(self, get_experiment, get_workers, get_configurations_2_float):
        """
        ['2 float', 'flat', 'so', 'mo.none', 'gbr', 'surr.vt.none', 'surr.ct.none', 'optimizer.random',
        'opt.vt.none', 'opt.ct.none', 'validator.mock', 'validator.internal.none', 'cs.best',
        'ted.quantity', 'mr.dynamic', 'mtl.onlybest', 'sc.time', 'rm.experiment_aware', 'dch.none', 'ss.mersenne']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(10)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_2_float[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        assert isinstance(list(list(cs.predictor.mapping_region_model.values())[0].mapping_surrogate_objective.keys())[
                              0].surrogate_instance, GradientBoostingRegressor)
        configs = []
        for i in range(0, 9):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_2_float[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type is Configuration.Type.FROM_SELECTOR
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = {"Y1": get_configurations_2_float[10]['Result']["Y1"]}
        predicted[0].results = results
        predicted[0].status['enabled'] = True
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        configs = configs + predicted
        assert len(configs) == 10
        experiment.add_configuration(predicted[0])
        assert isinstance(list(list(cs.predictor.mapping_region_model.values())[0].mapping_surrogate_objective.keys())[
                              0].surrogate_instance, GaussianProcessRegressor)
        experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        experiment.dump("Results")

    def test_11(self, get_experiment, get_workers, get_configurations_all_types):
        """
        ['1 nom 1 float 1 nom 1 int 1 ord, 'hierarchical', 'so', 'mo.none', 'mab-brr',
        'surr.vt.none', 'surr.ct.none-y', 'optimizer.bee-gwo', 'opt.vt.none', 'opt.ct.y-none',
        'validator.mock', 'validator.internal.none', 'cs.random', 'ted.quantity', 'mr.none',
        'mtl.oldnewratio-onlybest', 'sc.guaranteed', 'rm.experiment_aware', 'dch.none', 'ss.mersenne']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(11)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(0, 9):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_all_types[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type is Configuration.Type.FROM_SELECTOR
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        predicted[0].results = results
        predicted[0].status['enabled'] = True
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        configs = configs + predicted
        assert len(configs) == 10
        experiment.add_configuration(predicted[0])
        experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        similar_experiments = cs.transfer_learning_orchestrator.ted_module.similar_experiments
        assert len(similar_experiments) == 1  # the source of the same search space, sampler, default and objective
        assert Objectives.from_description(similar_experiments[0]["Objectives"]) == experiment.objectives
        experiment.dump("Results")

    def test_12(self, get_experiment, get_workers, get_configurations_all_types):
        """
        ['1 nom 1 float 1 nom 1 int 1 ord', 'hierarchical', 'so', 'mo.none', 'framab-tpe',
        'surr.vt.none', 'surr.ct.none-y', 'optimizer.de-cmaes', 'opt.vt.none-af', 'opt.ct.y-none',
        'validator.mock', 'validator.internal.none', 'cs.best', 'ted.none', 'mr.fsl', 'mtl.none',
        'sc.fsl', 'rm.experiment_aware', 'dch.none', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(12)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(0, 9):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_all_types[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type is Configuration.Type.FROM_SELECTOR
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        predicted[0].results = results
        predicted[0].status['enabled'] = True
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        configs = configs + predicted
        assert len(configs) == 10
        experiment.add_configuration(predicted[0])
        experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        similar_experiments = cs.transfer_learning_orchestrator.ted_module.similar_experiments
        assert len(similar_experiments) == 1  # the source of the same search space, sampler, default and objective
        assert Objectives.from_description(similar_experiments[0]["Objectives"]) == experiment.objectives
        model_transfer = cs.transfer_learning_orchestrator.transfer_submodules["Model_transfer"]
        assert model_transfer.was_model_transferred
        experiment.dump("Results")

    def test_13(self, get_experiment, get_workers, get_configurations_all_types):
        """
        ['1 nom 1 float 1 nom 1 int 1 ord', 'flat', 'so', 'mo.none', 'brr', 'surr.vt.none', 'surr.ct',
        'optimizer.sade', 'opt.vt.none', 'opt.ct', 'validator.mock', 'validator.internal.none', 'cs.random',
        'ted.quantity', 'mr.dynamic', 'mtl.none', 'sc.bad', 'rm.experiment_aware', 'dch.none', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(13)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(0, 9):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_all_types[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type is Configuration.Type.FROM_SELECTOR
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        predicted[0].results = results
        predicted[0].status['enabled'] = True
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        configs = configs + predicted
        assert len(configs) == 10
        experiment.add_configuration(predicted[0])
        experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        similar_experiments = cs.transfer_learning_orchestrator.ted_module.similar_experiments
        assert len(similar_experiments) == 1  # the source of the same search space, sampler, default and objective
        assert Objectives.from_description(similar_experiments[0]["Objectives"]) == experiment.objectives
        experiment.dump("Results")

    @staticmethod
    def _selection_for_flat_space_with_conditional_parameters(get_experiment, get_configurations_all_types):
        """
        'test_case_13': flat search space with the conditional parameters N01 {F1, N1} and N02 {I1, O1}, a measured
        default as in test_13 and no transfer learning, so the model is asked from the first proposal.
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(13)
        del experiment_description["TransferLearning"]
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        default_config_handler = DefaultConfigHandlerOrchestrator().get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        default_configuration.results = {"Y1": get_configurations_all_types[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        return experiment, ConfigurationSelection(experiment, ReconfigurationModule(experiment))

    BRANCH_PARAMETERS = {
        "Context.SearchSpace.N0.N01": {"Context.SearchSpace.N0", "Context.SearchSpace.N0.N01.F1",
                                       "Context.SearchSpace.N0.N01.N1"},
        "Context.SearchSpace.N0.N02": {"Context.SearchSpace.N0", "Context.SearchSpace.N0.N02.I1",
                                       "Context.SearchSpace.N0.N02.O1"},
    }

    def test_flat_space_with_conditional_parameters_proposes_model_predictions(
            self, get_experiment, get_workers, get_configurations_all_types):
        """
        A configuration is measured with its active parameters only, as in a real run, and that is what gets fed
        back. Once model proposals start, they come from measurements of both branches, each lacking the other
        branch's parameters.
        """
        experiment, cs = self._selection_for_flat_space_with_conditional_parameters(
            get_experiment, get_configurations_all_types)

        rounds_after_first_prediction = 0
        for i in range(len(get_configurations_all_types)):
            evaluated, sent = cs.send_new_configurations_to_measure("", "", "", get_workers)
            configuration = sent[0]
            assert set(evaluated[0].parameters) == self.BRANCH_PARAMETERS[evaluated[0].parameters["Context.SearchSpace.N0"]]
            assert set(configuration.parameters) == self.BRANCH_PARAMETERS[configuration.parameters["Context.SearchSpace.N0"]]
            configuration.results = {"Y1": get_configurations_all_types[i]['Result']["Y1"]}
            configuration.status['enabled'] = True
            configuration.status['measured'] = True
            configuration.status['evaluated'] = True
            experiment.add_configuration(configuration)
            if rounds_after_first_prediction > 0:
                rounds_after_first_prediction += 1
            elif configuration.type is Configuration.Type.PREDICTED:
                rounds_after_first_prediction = 1
            if rounds_after_first_prediction == 3:
                break

        assert rounds_after_first_prediction == 3, "no PREDICTED configuration was proposed within the fixture's results"
        assert all(set(c.parameters) == self.BRANCH_PARAMETERS[c.parameters["Context.SearchSpace.N0"]]
                   for c in experiment.evaluated_configurations)

    def test_prediction_that_differs_from_an_evaluated_configuration_only_in_inactive_values_is_replaced_by_a_sample(
            self, get_experiment, get_workers, get_configurations_all_types):
        experiment, cs = self._selection_for_flat_space_with_conditional_parameters(
            get_experiment, get_configurations_all_types)
        prefix = "Context.SearchSpace.N0"
        evaluated = {prefix: f"{prefix}.N01", f"{prefix}.N01.F1": 12.5, f"{prefix}.N01.N1": f"{prefix}.N01.N1.N11"}
        experiment.add_evaluated_configuration_to_experiment(
            Configuration(evaluated, Configuration.Type.FROM_SELECTOR, experiment.unique_id))
        # the model proposes the evaluated configuration, with other values in the parameters of the branch N02
        proposal = {**evaluated, f"{prefix}.N02.I1": 11, f"{prefix}.N02.O1": f"{prefix}.N02.O1.O11", "Y1": 1.0}
        region = cs.predictor.search_space.regions[0]
        model = cs.predictor.mapping_region_model[region]
        model.predict = lambda parameters, configurations: pd.DataFrame([proposal])
        model.ranked_criteria = [Criterion("Y1", minimization=True)]

        configurations, _ = cs.send_new_configurations_to_measure("", "", "", get_workers)

        assert [c.type for c in configurations] == [Configuration.Type.FROM_SELECTOR]
        assert configurations[0].parameters != evaluated

    def test_14(self, get_experiment, get_workers, get_configurations_2_float):
        """
        ['2 float', 'flat', 'so', 'mo.none', 'lr', 'surr.vt.none', 'surr.ct.none',
        'optimizer.pso', 'opt.vt.none', 'opt.ct.none',  'validator.mock', 'validator.internal.none', 'cs.best',
        'ted.quantity', 'mr.fsl', 'mtl.none', 'sc.fsl', 'rm.experiment_aware', 'dch.none', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(14)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_2_float[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        assert isinstance(list(list(cs.predictor.mapping_region_model.values())[0].mapping_surrogate_objective.keys())[
                              0].surrogate_instance, LinearRegression)
        configs = []
        for i in range(0, 9):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            results = {"Y1": get_configurations_2_float[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type is Configuration.Type.FROM_SELECTOR
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
        results = {"Y1": get_configurations_2_float[10]['Result']["Y1"]}
        predicted[0].results = results
        predicted[0].status['enabled'] = True
        predicted[0].status['measured'] = True
        predicted[0].status['evaluated'] = True
        configs = configs + predicted
        assert len(configs) == 10
        experiment.add_configuration(predicted[0])
        assert isinstance(list(list(cs.predictor.mapping_region_model.values())[0].mapping_surrogate_objective.keys())[
                              0].surrogate_instance, GaussianProcessRegressor)
        experiment.send_state_to_db()

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        experiment.dump("Results")

    def test_15(self, get_experiment, get_workers, get_configurations_test_case_15):
        """
        ['3 nom 3 float 2 int 1 ord', 'hierarchical (4 levels)', 'so', 'mo.none', 'lr-svr-gbr-brr',
        'surr.vt.none', 'surr.ct', 'optimizer.random-moea', 'opt.vt.none', 'opt.ct', 'validator.mock', 'cs.best',
        'ted.none', 'mr.none', 'mtl.none', 'sc.time', 'rm.quantity', 'dch.none', 'ss.sobol']
        """
        experiment_description, search_space = get_experiment(15)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(10):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = {"Y1": get_configurations_test_case_15[i]['Result']["Y1"]}
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_energy_experiment(self, get_energy_experiment_and_search_space, get_workers, get_energy_configurations):
        """
        Energy experiment, test energy validator
        """
        experiment_description, search_space = get_energy_experiment_and_search_space
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(30):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = get_energy_configurations[i]['Result']
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            experiment.measured_configurations.append(predicted[0])

        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_duplicate_leaf_hyperparameter_name_reused_along_one_branch_is_disambiguated(
            self, get_experiment, get_workers, get_configurations_test_case_16):
        """
        Tests duplication of parameter names. Where the same leaf hyperparameter name ('X') resides at two different levels
        of the same branch (N0.N01.X, itself Nominal, has a child also named 'X').
        """
        # The model proposes only if every region on the path of a configuration validates its surrogate, and the
        # child regions hold 6-10 rows of their branch: they are validated on 2-4 held-out rows, whose split (and the
        # surrogates, and the optimizer) are random. Unseeded, about one run in ten has no proposal at all.
        random.seed(0)
        np.random.seed(0)
        pg.set_global_rng_seed(0)
        experiment_description, search_space = get_experiment(16)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        possible_key_sets = (
            {"Context.SearchSpace.N0", "Context.SearchSpace.N0.N02.F1"},
            {"Context.SearchSpace.N0", "Context.SearchSpace.N0.N01.X"},
            {"Context.SearchSpace.N0", "Context.SearchSpace.N0.N01.X", "Context.SearchSpace.N0.N01.X.XA.X"},
        )
        for i in range(20):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            predicted[0].results = get_configurations_test_case_16[i]['Result']
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            assert predicted[0].type in [Configuration.Type.FROM_SELECTOR, Configuration.Type.PREDICTED]
            assert set(predicted[0].parameters.keys()) in possible_key_sets
            experiment.measured_configurations.append(predicted[0])

        assert any([c.type is Configuration.Type.PREDICTED for c in configs])

    def test_proposed_configurations_match_worker_capacity_with_few_shot_configuration_transfer(
            self, get_experiment, get_workers, get_configurations_float_nom):
        """
        ['1 float 1 nom', 'flat', 'so', 'mo.none', 'brr', 'surr.vt.none', 'surr.ct',
        'optimizer.gaco', 'opt.vt.none', 'opt.ct', 'validator.quality', 'validator.internal.none', 'cs.best',
        'ted.quantity', 'mr.dynamic', 'mtl.fsl', 'sc.fsl', 'rm.experiment_aware', 'dch.none', 'ss.sobol']
        """
        rdb.cleanup()
        rdb.restore()
        experiment_description, search_space = get_experiment(17)
        experiment = Experiment(experiment_description, search_space)
        experiment.database.write_one_record("Experiment_description", experiment.get_experiment_description_record())
        experiment.database.write_one_record(
            "Search_space", get_search_space_record(search_space, experiment.unique_id)
        )
        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=experiment)
        default_configuration = default_config_handler.get_default_configuration()
        assert isinstance(default_configuration, Configuration)
        default_configuration.results = {"Y1": get_configurations_float_nom[10]['Result']["Y1"]}
        default_configuration.status['measured'] = True
        default_configuration.status['evaluated'] = True
        experiment.default_configuration = default_configuration
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))
        configs = []
        for i in range(12):
            predicted, measured = cs.send_new_configurations_to_measure("", "", "", get_workers)
            assert len(predicted) == 1
            results = {"Y1": get_configurations_float_nom[i]['Result']["Y1"]}
            predicted[0].results = results
            predicted[0].status['enabled'] = True
            predicted[0].status['measured'] = True
            predicted[0].status['evaluated'] = True
            configs = configs + predicted
            assert len(configs) == i + 1
            experiment.add_configuration(predicted[0])
            experiment.send_state_to_db()

        assert sum(c.type is Configuration.Type.TRANSFERRED for c in configs) <= 1
        configuration_transfer = cs.transfer_learning_orchestrator.transfer_submodules["Configuration_transfer"]
        assert configuration_transfer.has_fired

        temp_region = list(cs.predictor.mapping_region_model.keys())[0]
        assert len(cs.predictor.mapping_region_model[temp_region].mapping_surrogate_objective) == 1  # SO
        experiment.dump("Results")

    def test_model_transfer_applies_the_recommended_surrogate_and_optimizer_to_every_model_of_the_target(
            self, get_experiment, get_workers):
        """
        Every model of the target, 'Model_0' and 'Model_1' (which has two regions), gets the surrogate and the optimizer
        that the model recommendation holds for it, each marked by a parameter of its own.
        """
        experiment_description, search_space = get_experiment(12)
        experiment = Experiment(experiment_description, search_space)
        cs = ConfigurationSelection(experiment, ReconfigurationModule(experiment))

        # 'Model_0' changes from a multi-armed bandit to a tree-structured Parzen estimator (a bandit does not build in the
        # numeric regions of 'Model_1'), the parameters of the estimators and the generations of the optimizers differ
        predictor_block = experiment.description["ConfigurationSelection"]["Predictor"]
        recommendation = {}
        for model_name, top_n_percent, generations in [("Model_0", 20, 7), ("Model_1", 30, 11)]:
            surrogate = deepcopy(predictor_block["Model_1"]["Surrogate"])
            surrogate["Instance"]["TreeParzenEstimator"]["Parameters"]["top_n_percent"] = top_n_percent
            optimizer = deepcopy(predictor_block[model_name]["Optimizer"])
            optimizer["Instance"]["MOEA"]["Generations"] = generations
            recommendation[model_name] = {"Surrogate": surrogate, "Optimizer": optimizer}
        # a similar experiment is found, and the model recommendation of the stub is the only transfer
        cs.transfer_learning_orchestrator = SimpleNamespace(
            ted_module=SimpleNamespace(analyse_experiments_similarity=lambda: [{"Exp_unique_ID": "similar"}]),
            transfer_submodules={"Model_transfer": SimpleNamespace(recommend_best_model=lambda _: recommendation),
                                 "Configuration_transfer": None})

        cs.send_new_configurations_to_measure("", "", "", get_workers)

        models = list(cs.predictor.mapping_region_model.values())
        assert sorted(model.model_name for model in models) == ["Model_0", "Model_1", "Model_1"]
        expected = {"Model_0": (20, 7), "Model_1": (30, 11)}
        for model in models:
            (surrogate,) = model.mapping_surrogate_objective
            (optimizer,) = model.mapping_optimizer_objective
            assert isinstance(surrogate, TreeParzenEstimator)
            assert (surrogate.top_n_percent, optimizer.generations) == expected[model.model_name]
