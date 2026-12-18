from typing import Callable

import pytest

import configuration_distribution.batched_distribution
import configuration_distribution.hybrid_distribution
from configuration_distribution.batched_distribution import BatchedDistribution
from configuration_distribution.hybrid_distribution import EventGate, HybridDistribution

EXPERIMENT_ID = "experiment-1"
CRASH_EXCHANGE = "experiment_crash_exchange"


class Crash(Exception):
    """The failure a test makes a component raise."""


def publishing_once_then_failing():
    """A `publish` that sends the first message and raises on every later one"""
    sent = []

    def publish(exchange, routing_key, body):
        sent.append(exchange)
        if len(sent) > 1:
            raise Crash("the broker is gone")
    return publish


def start_batched_capacity_request(monkeypatch) -> Callable:
    """Dispatches a capacity request of the batched distribution whose publish fails; returns what stops its threads"""
    monkeypatch.setattr(configuration_distribution.batched_distribution, "publish", publishing_once_then_failing())
    distribution = BatchedDistribution({"BatchedDistribution": {"BatchSize": 1}})
    distribution.dispatch(EXPERIMENT_ID, "")  # the first wave is proposed at once
    distribution.dispatch(EXPERIMENT_ID, "")
    return lambda: None


def start_hybrid_capacity_request(monkeypatch) -> Callable:
    """Dispatches a capacity request of the hybrid distribution whose publish fails; returns what stops its threads"""
    monkeypatch.setattr(configuration_distribution.hybrid_distribution, "publish", publishing_once_then_failing())
    distribution = HybridDistribution({"HybridDistribution": {"BatchSize": 1, "InitialTimeoutInSeconds": 30}})
    distribution.dispatch(EXPERIMENT_ID, "")  # the first wave is proposed at once
    distribution.dispatch(EXPERIMENT_ID, "")
    return lambda: None


def start_gate_timeout(monkeypatch) -> Callable:
    """Starts a gate that nobody reaches, so its timeout releases it and its cleanup fails; returns what stops its timer"""
    def failing_cleanup(stats):
        raise Crash("the cleanup failed")

    return EventGate(EXPERIMENT_ID, 5, 0.05, failing_cleanup).timer.cancel


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
class TestCrashOfADistributionThread:
    @pytest.mark.parametrize("start", [start_batched_capacity_request, start_hybrid_capacity_request, start_gate_timeout],
                             ids=["batched capacity request", "hybrid capacity request", "gate timeout"])
    def test_crash_of_a_thread_of_a_distribution_is_reported_to_its_experiment(self, start, monkeypatch, crash_reports, wait_until):
        stop = start(monkeypatch)
        try:
            assert wait_until(lambda: crash_reports)
        finally:
            stop()

        assert [(exchange, routing_key) for exchange, routing_key, _ in crash_reports] == [(CRASH_EXCHANGE, EXPERIMENT_ID)]
