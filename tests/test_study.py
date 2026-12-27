from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

import pytest

from peakcycle import Cycle, PowerLimit
from peakcycle.data import group_hours, load, prepare
from peakcycle.study import hourly_means

DATA = Path(__file__).resolve().parents[1] / "data" / "appliances.csv"


def test_preparation_keeps_complete_hours_and_rejects_a_gap():
    start = datetime(2020, 1, 1)
    rows = [(start + timedelta(minutes=i*10), i) for i in range(8)]
    assert list(group_hours(rows)) == [["2020-01-01 00:00:00", 0, 1, 2, 3, 4, 5]]
    with pytest.raises(ValueError):
        list(group_hours(rows[:3] + rows[4:]))
    with pytest.raises(ValueError):
        list(group_hours(rows[1:]))


def test_unexpected_download_is_rejected(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not the UCI archive")
    with pytest.raises(ValueError, match="checksum"):
        prepare(bad, tmp_path / "output.csv")
    assert not (tmp_path / "output.csv").exists()


def test_energy_is_conserved_for_all_offsets_including_wrap():
    start, watts, hours = load(DATA)
    assert len(watts) == 19734 and len(hours) == 3289
    assert start == datetime(2016, 1, 11, 17)
    assert hourly_means(watts, 0) == hours
    for shift in range(6):
        shifted = hourly_means(watts, shift)
        assert sum(watts) == 6 * sum(shifted)
        assert 6 * shifted[-1] == sum(watts[len(watts)-6+shift:] + watts[:shift])


def test_all_hourly_alignments_can_hide_the_same_short_pulse():
    fine = (600, 0, 0, 0, 0, 0)
    assert Cycle(fine, 10, 600, 600).plan(150).capacity_wh == Fraction(1500, 19)
    for i in range(6):
        hourly = hourly_means(fine, i)
        assert hourly == (100,)
        assert Cycle(hourly, 60, 600, 600).plan(150).capacity_wh == 0


def test_actual_trace_has_a_tight_energy_lower_bound_and_feasible_dispatch():
    origin, watts, hourly = load(DATA)
    cycle = Cycle(watts, 10, 5000, 5000)
    plan = cycle.plan(2500)
    first, count = plan.critical_window
    assert origin + timedelta(minutes=10*first) == datetime(2016, 1, 24, 8, 20)
    window = watts[first:first+count]
    assert count == 6 and min(window) > 2500
    required = Fraction(sum(window) - 6*2500, 6) / cycle.efficiency
    assert required == plan.capacity_wh
    assert max(cycle.replay(plan)) == 2500
    coarse = Cycle(hourly, 60, 5000, 5000).plan(2500)
    best = cycle.lowest_cap(coarse.capacity_wh)
    assert best.cap_w == 3170 and best.capacity_wh <= coarse.capacity_wh
    assert cycle.plan(best.cap_w - 1).capacity_wh > coarse.capacity_wh
    with pytest.raises(PowerLimit):
        cycle.plan(max(watts) - 5001)
