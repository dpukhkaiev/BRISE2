"""Pytest plugin that splits the collected tests into shards.

    pytest --num-shards 5 --shard-id 2

Every process collects the same tests and keeps the ones of its shard. The tests are put in the order of their node ids
and the one at position i belongs to shard i % num_shards: a function's cases (which share their node-id prefix and so
stay next to each other) are spread evenly over the shards, and the assignment doesn't depend on the order in which a
process collected them. The split is made after -k/-m, so the shards divide what these options selected. Tests of
other shards are reported as deselected; a shard keeps its tests in their collection order.
"""
import pytest


def pytest_addoption(parser):
    group = parser.getgroup("shards", "splitting the tests between several runs")
    group.addoption("--num-shards", type=int, default=None, help="split the tests into this many shards")
    group.addoption("--shard-id", type=int, default=None, help="run this shard, from 0 to num-shards - 1")


def pytest_configure(config):
    num_shards = config.getoption("num_shards")
    shard_id = config.getoption("shard_id")
    if num_shards is None and shard_id is None:
        return
    if num_shards is None or shard_id is None:
        raise pytest.UsageError("--num-shards and --shard-id must be given together")
    if num_shards < 1:
        raise pytest.UsageError(f"--num-shards must be at least 1, got {num_shards}")
    if not 0 <= shard_id < num_shards:
        raise pytest.UsageError(f"--shard-id must be from 0 to {num_shards - 1}, got {shard_id}")


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    num_shards = config.getoption("num_shards")
    if num_shards is None:
        return
    shard_id = config.getoption("shard_id")

    position = {id(item): index for index, item in enumerate(sorted(items, key=lambda item: item.nodeid))}
    kept = [item for item in items if position[id(item)] % num_shards == shard_id]
    deselected = [item for item in items if position[id(item)] % num_shards != shard_id]

    config.hook.pytest_deselected(items=deselected)
    items[:] = kept
