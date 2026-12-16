import datetime

import pytest

from stop_condition.time_based import TimeBased


@pytest.mark.parametrize("seconds_since_start, decision", [(10, True), (1, False)], ids=["limit passed", "limit not passed yet"])
def test_time_limit_counts_from_the_given_start_time(get_time_limit_description, seconds_since_start, decision):
    description = get_time_limit_description(5)
    start_time = datetime.datetime.now() - datetime.timedelta(seconds=seconds_since_start)
    time_based = TimeBased(description["Instance"]["TimeBasedSC"], description, "experiment-id", start_time, 0)

    time_based.is_finish()

    assert time_based.decision is decision
