__doc__ = """
Main module for running BRISE optimization process."""

import json
import logging
import os
import pickle
import threading
from enum import Enum
from sys import argv
from typing import Optional

import pika
from configuration_selection.configuration_selection import ConfigurationSelection
from default_config_handler.default_configuration_handler_orchestrator import DefaultConfigHandlerOrchestrator
from core_entities.configuration import Configuration
from core_entities.experiment import Experiment
from core_entities.search_space import Hyperparameter, get_search_space_record, SearchSpace

from logger.default_logger import BRISELogConfigurator
from repeater.repeater_selector import RepeaterOrchestration
from stop_condition.stop_condition_selector import StopConditionSelector
from tools.front_API import API
from tools.initial_config import load_experiment_setup
from tools.rabbitmq_common_tools import delete_queues, publish

from tools.mongo_dao import MongoDB
from WorkerServiceClient.WSClient_events import WSClient

from reconfiguration.reconfiguration_module import ReconfigurationModule
from reconfiguration.reconfiguration_behaviour_mock import ReconfigurationBehaviourMock

logging.getLogger("pika").setLevel(logging.WARNING)


class ComponentCrash(Exception):
    """A thread of a component of the experiment crashed; the message is its report."""


class MainThread(threading.Thread):
    """
    This class runs Main functionality in a separate thread,
    connected to the `default_configuration_results_exchange` and `configurations results queue` as a consumer.
    """

    class State(int, Enum):
        RUNNING = 0
        SHUTTING_DOWN = 1
        IDLE = 2

    # the exchanges of an experiment's own queues, named `<exchange><experiment id>`
    EXPERIMENT_EXCHANGES = ['task_result_exchange', 'measurement_results_exchange',
                            'default_configuration_results_exchange', 'configurations_results_exchange',
                            'stop_experiment_exchange', 'check_stop_condition_expression_exchange', 'logging_exchange',
                            'get_worker_capacity_exchange', 'get_new_configuration_exchange',
                            'measure_new_configuration_exchange', 'process_tasks_exchange', 'experiment_api_exchange',
                            'reconfiguration_exchange', 'experiment_crash_exchange']

    def __init__(self, experiment_setup: [Experiment, Hyperparameter] = None):
        """
        The function for initializing main thread
        :param experiment_setup: fully initialized experiment, r.g from a POST request
        """
        super(MainThread, self).__init__()
        self._is_interrupted = False
        self.conf_lock = threading.Lock()
        self._stop_lock = threading.Lock()  # guards the two fields below
        self._can_be_stopped = False  # True once the experiment's queues are bound, so that a Stop sent to the experiment reaches it
        self._pending_stop: Optional[str] = None  # the reason of a Stop requested before the queues are bound
        self._state = self.State.IDLE
        self.experiment_setup = experiment_setup

        self.sub = API()  # front-end subscribers
        if __name__ == "__main__":
            self.logger = BRISELogConfigurator().get_logger(__name__)
        else:
            self.logger = logging.getLogger(__name__)

        self.experiment: Experiment = None
        self.connection: pika.BlockingConnection = None
        self.consume_channel = None
        self.wsc_client: WSClient = None
        self.database: MongoDB = None
        self.is_transfer_enabled = False

    def run(self):
        """
        The entry point to the main node functionality - measuring default Configuration.
        When the default Configuration finishes its evaluation, the first set of Configurations will be
        sampled for evaluation (respectively, the queues for Configuration measurement results initialize).
        Whatever ends the run, a crash included, the termination event is published and the state is IDLE again;
        a crash is then sent to the clients as a `crash` event with its reason.
        """
        self._state = self.State.RUNNING
        crash_reason: Optional[str] = None
        try:
            self._run_experiment()
        except Exception as error:
            crash_reason = f"{type(error).__name__}: {error}"
            raise
        finally:
            self._end_experiment(crash_reason)

    def _run_experiment(self):
        """
        Builds the experiment and its components and listens to the experiment's queues until it is stopped.
        """
        self.logger.info("Starting BRISE")
        self.sub.send('log', 'info', message="Starting BRISE")

        if not self.experiment_setup:
            # Check if main.py running with a specified experiment description file path
            if len(argv) > 1:
                exp_desc_file_path = argv[1]
            else:
                exp_desc_file_path = './Resources/EnergyExperiment/EnergyExperiment.json'
                log_msg = f"The Experiment Setup was not provided and the path to an experiment file was not specified." \
                          f" The default one will be executed: {exp_desc_file_path}"
                self.logger.warning(log_msg)
                self.sub.send('log', 'warning', message=log_msg)
            experiment_description, search_space = load_experiment_setup(exp_desc_file_path)
        else:
            experiment_description = self.experiment_setup
            search_space = SearchSpace(self.experiment_setup["Context"]["SearchSpace"])

        os.makedirs("./Results/", exist_ok=True)

        # Initializing instance of Experiment - main data holder.
        self.experiment = Experiment(experiment_description, search_space)

        # initialize connection to rabbitmq service
        self.connection = pika.BlockingConnection(
            pika.ConnectionParameters(
                os.getenv("BRISE_EVENT_SERVICE_HOST"),
                int(os.getenv("BRISE_EVENT_SERVICE_AMQP_PORT"))
            )
        )
        self.consume_channel = self.connection.channel()
        self.create_and_bind_queues()
        self.consume_channel.basic_consume(queue='default_configuration_results_exchange' + self.experiment.unique_id, auto_ack=True,
                                           on_message_callback=self.get_default_configurations_results)
        self.consume_channel.basic_consume(queue='configurations_results_exchange' + self.experiment.unique_id, auto_ack=True,
                                           on_message_callback=self.get_configurations_results)
        self.consume_channel.basic_consume(queue='stop_experiment_exchange' + self.experiment.unique_id, auto_ack=True,
                                           on_message_callback=self.stop)
        self.consume_channel.basic_consume(queue='experiment_crash_exchange' + self.experiment.unique_id, auto_ack=True,
                                           on_message_callback=self.crash)
        self.consume_channel.basic_consume(queue="experiment_api_exchange" + self.experiment.unique_id, auto_ack=True,
                                           on_message_callback=self.experiment_api)
        self.consume_channel.basic_consume(queue="logging_exchange" + self.experiment.unique_id, auto_ack=True,
                                           on_message_callback=self.logging_api)
        with self._stop_lock:
            self._can_be_stopped = True
            if self._pending_stop is not None:
                self._publish_stop(self._pending_stop)
                self._pending_stop = None

        # initialize connection to the database
        self.database = MongoDB(
            os.getenv("BRISE_DATABASE_HOST"),
            int(os.getenv("BRISE_DATABASE_PORT")),
            os.getenv("BRISE_DATABASE_NAME"),
            os.getenv("BRISE_DATABASE_USER"),
            os.getenv("BRISE_DATABASE_PASS")
        )

        # write initial settings to the database
        self.database.write_one_record("Experiment_description", self.experiment.get_experiment_description_record())
        self.database.write_one_record(
            "Search_space", get_search_space_record(self.experiment.search_space, self.experiment.unique_id)
        )
        self.experiment.send_state_to_db()

        self.sub.send('experiment', 'description',
                      experiment_id=self.experiment.unique_id,
                      experiment_description=self.experiment.get_description_without_search_space(),
                      regions=self.experiment.search_space.describe_regions()
                      )
        self.logger.debug("Experiment description and search space regions sent to the API.")

        # Create the reconfiguration module: its registry holds the effectors of the components built next.
        self.reconfiguration_module = ReconfigurationModule(self.experiment)
        effector_registry = self.reconfiguration_module.executor.registry

        # Create and launch Stop Condition services in separate threads.
        self.stop_condition_selector = StopConditionSelector(effector_registry)
        self.stop_condition_selector.launch_stop_condition_threads(self.experiment.unique_id)

        # Instantiate main-node's client for the task and result exchanges with the workers, establish connection.
        self.wsc_client = WSClient(self.experiment.unique_id)

        # Initialize Repetition Manager - a mechanism for handling nondeterminism.
        RepeaterOrchestration(experiment_id=self.experiment.unique_id, effector_registry=effector_registry, experiment=self.experiment)

        self.configuration_selection = ConfigurationSelection(self.experiment, self.reconfiguration_module)
        self.behaviour_mock = ReconfigurationBehaviourMock(self.reconfiguration_module, self.configuration_selection, self.stop_condition_selector)

        # Receive reconfiguration requests once all the components have registered their effectors.
        self.reconfiguration_module.start_listening()

        dch_o = DefaultConfigHandlerOrchestrator()
        default_config_handler = dch_o.get_default_configuration_handler(experiment=self.experiment)
        temp_msg = "Measuring default Configuration."
        self.logger.info(temp_msg)
        self.sub.send('log', 'info', message=temp_msg)
        default_configuration = default_config_handler.get_default_configuration()
        self.experiment.add_evaluated_configuration_to_experiment(default_configuration)

        dictionary_dump = {"configuration": default_configuration.to_json()}
        body = json.dumps(dictionary_dump)

        self.consume_channel.basic_publish(exchange='measure_new_configuration_exchange',
                                           routing_key=self.experiment.unique_id,
                                           body=body)
        # listen all queues with responses until the _is_interrupted flag is False
        while not self._is_interrupted:
            self.consume_channel.connection.process_data_events(time_limit=1)  # 1 second

    def _end_experiment(self, crash_reason: Optional[str]):
        """
        Ends the experiment, whether it was stopped or crashed: publishes the termination event, which stops the
        components of the experiment, deletes the experiment's queues, closes the connection and sets the state to IDLE,
        and then sends the crash, if there was one, to the clients.
        A failure of one step is logged and does not keep the next from running.
        :param crash_reason: why the experiment crashed, None if it was stopped
        """
        self.logger.info(f"{__name__} is shutting down.")
        if self.experiment is not None:
            try:
                publish(exchange='experiment_termination_exchange', routing_key=self.experiment.unique_id, body='')
            except Exception:
                self.logger.exception("The termination event of the experiment was not published.")
            try:
                delete_queues(self.queue_names())
            except Exception:
                self.logger.exception("The queues of the experiment were not deleted.")
        if self.connection is not None and self.connection.is_open:
            try:
                self.connection.close()
            except Exception:
                self.logger.exception("The connection of the experiment was not closed.")
        self._state = self.State.IDLE
        if crash_reason is not None:
            try:
                self.sub.send('crash', 'experiment',
                              experiment_id=self.experiment.unique_id if self.experiment is not None else None,
                              reason=crash_reason)
            except Exception:
                self.logger.exception("The crash of the experiment was not sent to the clients.")

    def get_default_configurations_results(self, ch, method, properties, body):
        """
        Callback function for the result of default configuration
        :param ch: pika.Channel
        :param method:  pika.spec.Basic.GetOk
        :param properties: pika.spec.BasicProperties
        :param body: result of measuring default configuration in bytes format
        """
        default_configuration = Configuration.from_json(body.decode())
        self.logger.info("Got DEFAULT config from Repeater")

        if default_configuration.status['measured']:
            self.logger.info("Configuration is measured")
            self.experiment.default_configuration = default_configuration
            self.database.update_record("Search_space", {"Exp_unique_ID": self.experiment.unique_id},
                                        {"Default_configuration": default_configuration.get_configuration_record()})
            self.database.update_record("Search_space", {"Exp_unique_ID": self.experiment.unique_id},
                                        {"SearchspaceObject": pickle.dumps(self.experiment.search_space)})

            temp_msg = f"Evaluated Default Configuration: {default_configuration}"
            self.logger.info(temp_msg)
            self.sub.send('log', 'info', message=temp_msg)
            evaluation_time = {"evaluation_time": default_configuration.get_evaluation_time()}

            # starting main work: building model and choosing configuration for measuring
            self.consume_channel.basic_publish(exchange='get_worker_capacity_exchange',
                                               routing_key=self.experiment.unique_id,
                                               body=f"{json.dumps(evaluation_time)}")

    def get_configurations_results(self, ch, method, properties, body):
        """
        Callback function for the result of all Configurations except Default
        :param ch: pika.Channel
        :param method:  pika.spec.Basic.GetOk
        :param properties: pika.spec.BasicProperties
        :param body: result of measuring any configuration except default in bytes format
        """
        with self.conf_lock:  # To be sure, that no Configuration will be added after satisfying all Stop Conditions.
            configuration = Configuration.from_json(body.decode())
            self.logger.info("Got REGULAR config from Repeater")
            if not self._is_interrupted and configuration.status['measured']:
                self.experiment.add_configuration(configuration)
                temp_msg = "-- New Configuration was evaluated. Building Target System model."
                self.logger.info(temp_msg)
                self.sub.send('log', 'info', message=temp_msg)
                evaluation_time = {"evaluation_time": configuration.get_evaluation_time()}

                # Behaviour mock for benchmarking
                self.behaviour_mock.new_configuration_measured(configuration)

                self.consume_channel.basic_publish(exchange='get_worker_capacity_exchange',
                                                   routing_key=self.experiment.unique_id,
                                                   body=f"{json.dumps(evaluation_time)}")

    def experiment_api(self, ch=None, method=None, properties=None, body=None):
        getattr(self.experiment, body.decode())()

    def logging_api(self, ch=None, method=None, properties=None, body=None):
        dictionary_dump = json.loads(body.decode())
        self.logger.info(dictionary_dump)

    def stop(self, ch=None, method=None, properties=None, body=None):
        """
        The function for stop main thread externally (e.g. from front-end)
        """
        with self.conf_lock:
            self.sub.send('log', 'info', message=f"Terminating experiment. Reason: {body}")
            self.logger.info(f"Terminating experiment. Reason: {body}")
            self._state = self.State.SHUTTING_DOWN
            self._is_interrupted = True
            optimal_configuration = self.experiment.get_final_report_and_result(
                reconf_actions=self.behaviour_mock.reconfiguration_action_amount,
                reconf_amount=self.reconfiguration_module.performed_reconfigurations)

            # Log reconfigurations
            self.logger.info("Performed reconfiguration actions: %s", self.behaviour_mock.reconfiguration_action_amount)
            self.logger.info("Performed reconfigurations: %s", self.reconfiguration_module.performed_reconfigurations)
            return optimal_configuration

    def request_stop(self, reason: str):
        """
        Asks the experiment to stop, from another thread. A Stop requested before the experiment's queues are bound is
        sent as soon as they are, and then stops the experiment as any Stop does.
        :param reason: why the experiment is stopped
        """
        with self._stop_lock:
            if self._can_be_stopped:
                self._publish_stop(reason)
            else:
                self._pending_stop = reason

    def _publish_stop(self, reason: str):
        publish(exchange='stop_experiment_exchange', routing_key=self.experiment.unique_id, body=reason)

    def crash(self, ch=None, method=None, properties=None, body=None):
        """
        Ends the experiment because a thread of one of its components crashed: no final report is made.
        :raises ComponentCrash: with the report of the crash
        """
        raise ComponentCrash(body.decode())

    def get_state(self):
        return self._state

    def queue_names(self) -> list:
        """
        The names of the queues of this experiment
        """
        return [exchange + self.experiment.unique_id for exchange in self.EXPERIMENT_EXCHANGES]

    def create_and_bind_queues(self):
        """
        The method to create a set of queues to provide communication for this experiment
        """
        for exchange in self.EXPERIMENT_EXCHANGES:
            queue_name = exchange + self.experiment.unique_id
            result = self.consume_channel.queue_declare(queue=queue_name)
            queue_name = result.method.queue
            self.consume_channel.queue_bind(queue=queue_name, exchange=exchange, routing_key=self.experiment.unique_id)


def run(experiment_setup=None):
    main = MainThread(experiment_setup)
    main.start()
    main.join()


if __name__ == "__main__":
    run()
