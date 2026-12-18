import pytest

from conftest import TIMEOUT_IN_S


def test_experiment_is_performed_once_its_final_event_has_stored_the_dump(make_client, main_node, description, tmp_path):
    client = make_client(f"{tmp_path}/serialized/")

    performed = client.perform_experiment(description, wait_for_results=TIMEOUT_IN_S)

    assert performed is True
    assert [file.name for file in (tmp_path / "serialized").iterdir()] == [main_node.dump_name]
    assert (tmp_path / "serialized" / main_node.dump_name).read_bytes() == main_node.dump


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")  # the consumer thread ends with the error
def test_dump_that_cannot_be_stored_stops_the_run_with_its_cause(make_client, description, tmp_path):
    (tmp_path / "occupied").write_text("")  # a folder cannot be created below a file
    client = make_client(f"{tmp_path}/occupied/serialized/")

    with pytest.raises(RuntimeError) as raised:
        client.perform_experiment(description, wait_for_results=TIMEOUT_IN_S)

    assert isinstance(raised.value.__cause__, OSError)


def test_experiment_is_refused_while_main_node_is_busy(make_client, main_node, description, tmp_path):
    main_node.running = True
    client = make_client(f"{tmp_path}/serialized/")

    performed = client.perform_experiment(description, wait_for_results=TIMEOUT_IN_S)

    assert performed is False
    assert "start" not in main_node.calls


def test_experiment_that_crashes_stops_the_run_with_its_reason_and_stores_no_dump(make_client, main_node, description, tmp_path):
    main_node.crash_reason = "ValueError: no tasks"
    client = make_client(f"{tmp_path}/serialized/")

    with pytest.raises(RuntimeError, match="ValueError: no tasks"):
        client.perform_experiment(description, wait_for_results=5)

    assert "download_dump" not in main_node.calls


def test_experiment_after_a_crashed_one_is_performed_normally(make_client, main_node, description, tmp_path):
    client = make_client(f"{tmp_path}/serialized/")
    main_node.crash_reason = "ValueError: no tasks"
    with pytest.raises(RuntimeError, match="ValueError: no tasks"):
        client.perform_experiment(description, wait_for_results=TIMEOUT_IN_S)
    main_node.crash_reason = None

    performed = client.perform_experiment(description, wait_for_results=TIMEOUT_IN_S)

    assert performed is True
    assert [file.name for file in (tmp_path / "serialized").iterdir()] == [main_node.dump_name]
