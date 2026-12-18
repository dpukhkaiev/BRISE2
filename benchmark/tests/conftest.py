"""A fake event service and main-node for the benchmark's client of main-node (`MainAPIClient`): the broker delivers the
messages that are published to a queue to its consumers, and the fake main-node answers the client's RPC calls as
`api-supreme.py` does."""
import base64
import json
import pickle
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Dict, List, Optional

import pytest

import benchmark_runner
from benchmark_runner import MainAPIClient

PRODUCT_CONFIGURATION = Path(__file__).parents[2] / "main_node/Resources/tests/test_cases_product_configurations/test_case_0.json"
TIMEOUT_IN_S = 30  # a client that never ends its wait fails the test after this time


class FakeBroker:
    """The queues of the event service"""

    def __init__(self):
        self._lock = threading.Lock()
        self._messages: Dict[str, List[bytes]] = {}

    def publish(self, queue: str, body: bytes):
        with self._lock:
            self._messages.setdefault(queue, []).append(body)

    def take(self, queue: str) -> List[bytes]:
        with self._lock:
            return self._messages.pop(queue, [])


class FakeChannel:

    def __init__(self, connection):
        self.connection = connection
        self._consumer_infos: Dict[str, Callable] = {}

    def basic_consume(self, queue: str, on_message_callback: Callable, auto_ack: bool = False):
        self._consumer_infos[queue] = on_message_callback

    def basic_ack(self, delivery_tag: int):
        pass


class FakeConnection:
    """A connection of the event service: `process_data_events` hands the queued messages to the channel's consumers"""

    def __init__(self, broker: FakeBroker):
        self.is_open = True
        self._broker = broker
        self._channels: List[FakeChannel] = []

    def channel(self) -> FakeChannel:
        self._channels.append(FakeChannel(self))
        return self._channels[-1]

    def process_data_events(self, time_limit: float = 0):
        for channel in self._channels:
            for queue, callback in list(channel._consumer_infos.items()):
                for body in self._broker.take(queue):
                    callback(channel, SimpleNamespace(delivery_tag=1), None, body)
        time.sleep(0.01)

    def close(self):
        self.is_open = False


class FakeMainNode:
    """The RPC side of `api-supreme.py`: an experiment that is started runs for `RUN_TIME_IN_S`, then main-node reports
    that it is idle and publishes the final event"""

    RUN_TIME_IN_S = 0.2

    def __init__(self, broker: FakeBroker, description: dict):
        self.running = False
        self.crash_reason: Optional[str] = None  # if set, the experiment ends with a crash event instead of the final event
        self.calls: List[str] = []
        self.dump_name = "exp_test_65dbabf44b9b24a2cb6352c3673f87318c1cbc31.pkl"
        self.dump = pickle.dumps(description)
        self._broker = broker
        self._description = description

    def call(self, action: str, param=""):
        self.calls.append(action)
        if action == "status":
            return {"MAIN_PROCESS": {"main process": self.running, "status": "running" if self.running else "none"}}
        if action == "start":
            assert pickle.loads(param) == self._description
            self.running = True
            threading.Timer(self.RUN_TIME_IN_S, self._finish).start()
            return {"MAIN_PROCESS": {"main process": True, "status": "running"}}
        if action == "download_dump":
            assert json.loads(param) == {"format": "pkl"}
            return {"status": "ok", "body": base64.b64encode(self.dump).decode(), "file_name": "./Results/" + self.dump_name}
        raise AssertionError(f"Unexpected call of main-node: {action}")

    def _finish(self):
        self.running = False
        if self.crash_reason is not None:
            self._broker.publish("benchmark_crash_queue", json.dumps({"experiment_id": "experiment-1", "reason": self.crash_reason}).encode())
        else:
            self._broker.publish("benchmark_final_queue", b"")


@pytest.fixture
def description() -> dict:
    """The product configuration of test case 0"""
    return json.loads(PRODUCT_CONFIGURATION.read_text())


@pytest.fixture
def main_node(monkeypatch, description) -> FakeMainNode:
    """The fake main-node, behind a fake event service that replaces pika's connections"""
    broker = FakeBroker()
    monkeypatch.setattr(benchmark_runner.pika, "BlockingConnection", lambda parameters: FakeConnection(broker))
    return FakeMainNode(broker, description)


@pytest.fixture
def make_client(main_node):
    """A `MainAPIClient` that stores dumps in the given folder and talks to the fake main-node"""
    clients = []

    def make(dump_storage: str) -> MainAPIClient:
        client = MainAPIClient("event-service", 49153, dump_storage)
        client.call = main_node.call
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.stop_client()
        client.customer_thread.join(timeout=5)
