import logging
import json
import threading

import pika

from reconfiguration.reconfiguration_executor import ReconfigurationExecutor

from core_entities.experiment import Experiment

from tools.rabbitmq_common_tools import RabbitMQConnection, publish

from contextlib import contextmanager
from copy import deepcopy
from typing import Dict, List, Optional, Union

class ReconfigurationModule():
    """Handle reconfiguration of all components

    A request (`change_variant`, `change_attributes`, and the wrappers) is checked when it is made and then pending until
    `check_for_reconfiguration()` applies it, once. Requests are made in batches: a batch is one `with batch():` block, or
    one message of the queue, and it is accepted or rejected as a whole. A request outside a block is a batch of one.

    The module is used by several threads: the listener of the queue, `ConfigurationSelection` and the main thread.
    One lock holds a batch while it is made and an apply while it runs.
    Every apply reports its outcome to the dashboard as a `reconfiguration` event, naming the batches it took."""

    def __init__(self, experiment: Experiment):
        """Set up the module of the experiment: the feature selection (a copy of the experiment's description), no pending
        request, and the executor, which owns the registry of the experiment's effectors."""
        self.logger = logging.getLogger(__name__)

        self.experiment = experiment

        self.performed_reconfigurations = 0

        # Current feature selection
        self._new_experiment_description = deepcopy(experiment.description)

        # Stores requested changes that will be performed by the executor, one per variability point and set of identifiers
        self._requested_changes = {}

        # The number of open `with batch():` blocks
        self._open_batches = 0

        # Held by a batch while it is made, and by an apply while it runs
        self._lock = threading.RLock()

        # The id of the batch being made (None: a batch made in the process), and the ids of the batches with a pending request
        self._batch_id = None
        self._pending_batch_ids = []

        self.executor = ReconfigurationExecutor()

    def start_listening(self):
        """Start the thread that receives the reconfiguration requests of the experiment from the queue.
        Called once the components have registered their effectors."""
        self.connection_thread = self._EventServiceConnection(self)
        self.connection_thread.start()

    @contextmanager
    def batch(self, batch_id: Optional[str] = None):
        """Collect the requests made in the block as one batch: all of them are accepted, or none.
        If the block raises, the requests of the block are dropped, and the exception propagates.
        A reconfiguration is not applied while a block is open, and another thread waits for the block to close.

        :param batch_id: the id that the event of the apply names the batch by; a block inside this one keeps it.
            A batch without an id is reported without one."""
        with self._lock:
            description_before = deepcopy(self._new_experiment_description)
            requested_changes_before = dict(self._requested_changes)
            pending_batch_ids_before = list(self._pending_batch_ids)
            batch_id_before = self._batch_id

            if batch_id is not None:
                self._batch_id = batch_id
            self._open_batches += 1
            try:
                yield
            except BaseException:
                self._new_experiment_description = description_before
                self._requested_changes = requested_changes_before
                self._pending_batch_ids = pending_batch_ids_before
                raise
            finally:
                self._open_batches -= 1
                self._batch_id = batch_id_before

    def change_variant(self, variability_point: str, new_feature: Union[List[Dict], Dict], parent_nodes: Optional[List] = None):
        """Request to change the given variability point to a new variant"""
        with self.batch():
            # Search variability point
            parent_keys_list = self._get_variability_point_keys(variability_point, parent_nodes)
            if len(parent_keys_list) == 0:
                if parent_nodes:
                    raise ValueError(f"Variability point {variability_point} with the parent nodes {parent_nodes} was not found in the feature selection")
                raise ValueError("Variability point " + variability_point + " was not found in the feature selection!")
            self._require_effector(variability_point, parent_nodes)

            # Update the feature selection
            for parent_keys in parent_keys_list:
                self._update_feature_selection(parent_keys, variability_point, new_feature)

            self._store_request(variability_point, new_feature, parent_nodes)

    def change_attributes(self, variability_point: str, new_attributes: dict):
        """Request to change the values of a component with a given variability point"""
        with self.batch():
            # Search variability point
            parent_keys_list = self._get_variability_point_keys(variability_point, None)
            if len(parent_keys_list) == 0:
                raise ValueError("Variability point " + variability_point + " was not found in the feature selection!")
            self._require_effector(variability_point + "_Attributes", None)

            # Update the feature selection
            for parent_keys in parent_keys_list:
                self._update_feature_selection_attributes(parent_keys, variability_point, new_attributes)

            self._store_request(variability_point + "_Attributes", new_attributes, None)

    def change_variants(self, change_requests: List[Dict]):
        """Wrapper for changing multiple variants at once, as one batch.

        :params change_request: Dictionaries in list must contain the keys "vp", "new_feature" and optionally "parent_nodes"
        """
        with self.batch():
            for request in change_requests:
                self._require_keys("variant", request, "vp", "new_feature")
                self.change_variant(request["vp"], request["new_feature"], request.get("parent_nodes"))

    def change_multiple_attributes(self, change_requests: List[Dict]):
        """Wrapper for changing multiple attributes at once, as one batch.

        :params change_request: Dictionaries in list must contain the keys "vp", "new_attributes"
        """
        with self.batch():
            for request in change_requests:
                self._require_keys("attributes", request, "vp", "new_attributes")
                self.change_attributes(request["vp"], request["new_attributes"])

    def _require_effector(self, variability_point: str, identifiers: Optional[List]):
        """Raise a ValueError if no effector of the variability point matches the identifiers: the request would change no component"""
        if self.executor.has_effector(variability_point, identifiers):
            return

        if identifiers:
            raise ValueError(f"Variability point {variability_point} has no component with the parent nodes {identifiers}")
        raise ValueError(f"Variability point {variability_point} has no component to change")

    def _store_request(self, variability_point: str, description: Union[List[Dict], Dict], identifiers: Optional[List]):
        """Store the request as the pending one for its variability point and identifiers. It replaces an earlier one and goes last"""
        key = (variability_point, frozenset(identifiers or []))
        self._requested_changes.pop(key, None)
        self._requested_changes[key] = {"vp": variability_point, "description": description, "identifiers": identifiers}
        if self._batch_id is not None and self._batch_id not in self._pending_batch_ids:
            self._pending_batch_ids.append(self._batch_id)

    def request_change(self, ch, method, properties, body):
        """Determine the requested change from the queue. One message is one batch: a single event or a list of events,
        named by the `correlation_id` of the message.
        A message that is rejected is logged and changes nothing. If the message has a `reply_to`, it is answered under
        its `correlation_id`: `{"status": "accepted"}`, or `{"status": "rejected", "msg": <the reason>}`."""
        try:
            event = json.loads(body.decode())
            events = event if isinstance(event, list) else [event]

            with self.batch(properties.correlation_id):
                for e in events:
                    self.__handle_change_request_event(e)
        except Exception as error:
            self.logger.error("Rejected the reconfiguration request %s: %s", body, error)
            self._reply(ch, properties, {"status": "rejected", "msg": str(error)})
            return

        self._reply(ch, properties, {"status": "accepted"})

    @staticmethod
    def _reply(ch, properties, message: dict):
        """Answer the message of a request under its `correlation_id`, on its `reply_to`. A message without one gets no reply"""
        if properties.reply_to is None:
            return

        ch.basic_publish(exchange="",
                         routing_key=properties.reply_to,
                         properties=pika.BasicProperties(correlation_id=properties.correlation_id),
                         body=json.dumps(message))

    def __handle_change_request_event(self, event: dict):
        """Request the change of the event"""
        if "type" not in event:
            raise ValueError(f"An event needs the key 'type': {event!r}")
        event_type = event["type"]
        event_data = event.get("data", {})

        if not isinstance(event_data, dict):
            raise ValueError(f"The 'data' of a '{event_type}' event must be a dictionary, got {event_data!r}")

        # Handle event based on type (call correct function)
        if event_type == "variant":
            self._require_keys(event_type, event_data, "vp", "new_feature")
            self.change_variant(event_data["vp"], event_data["new_feature"], event_data.get("parent_nodes", None))
        elif event_type == "attributes":
            self._require_keys(event_type, event_data, "vp", "new_attributes")
            self.change_attributes(event_data["vp"], event_data["new_attributes"])
        else:
            raise ValueError(f"Unknown event type '{event_type}'; the valid types are 'variant' and 'attributes'")

    @staticmethod
    def _require_keys(event_type: str, event_data: dict, *keys: str):
        """Raise a ValueError naming the first of the keys that the data of the event lacks"""
        for key in keys:
            if key not in event_data:
                raise ValueError(f"A '{event_type}' event needs the key '{key}' in its data: {event_data!r}")

    def check_for_reconfiguration(self) -> bool:
        """Apply the pending requests. Return True if a reconfiguration was performed, and False if no request is
        pending or a batch of this thread is open (its requests are applied by the next call after it). A batch that
        another thread has open is waited for. A failure raises."""
        with self._lock:
            if self._open_batches > 0 or len(self._requested_changes) == 0:
                return False

            self.logger.info("Performing reconfiguration...")
            self._reconfigure()

            return True

    def _reconfigure(self):
        """Performs the reconfiguration: every pending request once, in the order requested, and reports its outcome:
        `applied`, or `failed` with the error, which then propagates. The requests are cleared afterwards, also when a
        change fails, so the failed request is not applied again."""
        batch_ids = list(self._pending_batch_ids)
        changes = [{"vp": request["vp"], "identifiers": request["identifiers"]} for request in self._requested_changes.values()]
        try:
            for request in self._requested_changes.values():
                self.executor.change(request["vp"], request["description"], deepcopy(self._new_experiment_description), request["identifiers"])
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"
            self.logger.error("Reconfiguration failed (batches %s, changes %s): %s", batch_ids, changes, reason)
            self.experiment.api.send("reconfiguration", "failed", batch_ids=batch_ids, changes=changes, error=reason)
            raise
        else:
            self.performed_reconfigurations += 1
            self.logger.info("Reconfiguration applied (batches %s, changes %s)", batch_ids, changes)
            self.experiment.api.send("reconfiguration", "applied", batch_ids=batch_ids, changes=changes)
        finally:
            self._requested_changes.clear()
            self._pending_batch_ids.clear()

    def _get_variability_point_keys(self, vp: str, required_parent_nodes: Optional[List] = None) -> List[List[str]]:
        """Returns a list of lists with parent keys for the variability point. All vps must have the given parent nodes. Otherwise they will be ignored"""
        paths = self._find_paths(self._new_experiment_description, vp)
        if required_parent_nodes is None or len(required_parent_nodes) == 0:
            return paths

        return [p for p in paths if set(p[-len(required_parent_nodes)-1:-1]) == set(required_parent_nodes)]

    def _find_paths(self, description: dict, search: str, parent_path: Optional[List[str]] = None) -> List[List[str]]:
        """Returns the paths (lists of keys, from the top of the description) of the keys named `search`. A match is not searched further down"""
        parent_path = parent_path or []
        paths = []

        for key, value in description.items():
            path = parent_path + [key]
            if key == search:
                paths.append(path)
            elif isinstance(value, dict):
                paths.extend(self._find_paths(value, search, path))

        return paths

    def _get_parent_of(self, path: List[str]) -> dict:
        """Returns the dict of the `_new_experiment_description` that holds the last key of the path (not a copy)"""
        parent = self._new_experiment_description
        for key in path[:-1]:
            parent = parent[key]

        return parent

    def _update_feature_selection(self, path: List[str], variability_point: str, new_value):
        """Update the `_new_experiment_description`"""
        parent = self._get_parent_of(path)
        parent[variability_point] = deepcopy(new_value)

    def _update_feature_selection_attributes(self, path: List[str], variability_point: str, new_attributes: dict):
        """Update all given values in the `_new_experiment_description` for the given path of keys"""
        parent = self._get_parent_of(path)

        for key, value in new_attributes.items():
            parent[variability_point][key] = deepcopy(value)

    class _EventServiceConnection(RabbitMQConnection):
        """
        This class is responsible for listening to 2 queues.
        1. `reconfiguration_exchange` queue for handleing reconfiguration requests.
        2. `stop_components` for shutting down configuration selection module (in case of BRISE Experiment termination).
        """

        def __init__(self, reconf_module):
            """
            The function for initializing consumer thread
            :param configuration_selection: instance of ConfigurationSelection class
            """
            self.reconf_module: ReconfigurationModule = reconf_module
            self.experiment_id = self.reconf_module.experiment.unique_id
            super().__init__(reconf_module)

        def bind_and_consume(self):
            self.termination_result = self.channel.queue_declare(queue='', exclusive=True)
            self.termination_queue_name = self.termination_result.method.queue
            self.channel.queue_bind(exchange='experiment_termination_exchange',
                                    queue=self.termination_queue_name,
                                    routing_key=self.experiment_id)

            self.channel.basic_consume(queue="reconfiguration_exchange" + self.experiment_id, auto_ack=True,
                                       on_message_callback=self.reconf_module.request_change)
            self.channel.basic_consume(queue=self.termination_queue_name, auto_ack=True,
                                       on_message_callback=self.stop)
