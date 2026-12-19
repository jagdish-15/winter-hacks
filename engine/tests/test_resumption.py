"""Tests for pipeline/opensky (resumption logic + earliest-date binary search) on synthetic data."""
import datetime as dt
import importlib
import sys
from pathlib import Path

import pytest

OPENSKY = Path(__file__).resolve().parents[2] / "pipeline" / "opensky"
sys.path.insert(0, str(OPENSKY))
R = importlib.import_module("resumption")
P = importlib.import_module("pull")

IST = R.IST
DAY = dt.date(2025, 1, 3)
BASE = [10.0] * R.N_SLOTS  # flat 10 departures per half-hour
NO_GAPS = [False] * R.N_SLOTS


def at(h, m=0, day=DAY):
    return dt.datetime(day.year, day.month, day.day, h, m, tzinfo=IST)


def idx(h, m=0):
    return R.slot_of(DAY, at(h, m))


def test_slot_zero_is_0530_ist_and_counts_by_prefix():
    assert R.slot_start(DAY, 0) == at(5, 30)
    assert idx(9, 0) == 7 and idx(9, 29) == 7 and idx(9, 30) == 8
    t0 = int(at(9, 5).timestamp())
    flights = [{"callsign": "IGO123 ", "firstSeen": t0}, {"callsign": "UAE15", "firstSeen": t0},
               {"callsign": None, "firstSeen": t0}, {"callsign": "AIC1", "firstSeen": t0 - 10 ** 6}]
    assert R.slot_counts(flights, DAY)[7] == 1
    assert R.slot_counts(flights, DAY, None)[7] == 3
    assert sum(R.slot_counts(flights, DAY)) == 1  # out-of-window flight dropped


def test_gap_slot_only_when_empty_in_clear_air():
    assert R.gap_slots([0, 0, 3], [5000.0, 100.0, 5000.0]) == [True, False, False]
    assert R.gap_slots([0], [None]) == [False]


def test_stoppage_then_resumption_and_backlog():
    counts = [10] * R.N_SLOTS
    for i in range(idx(7), idx(9, 30)):  # 07:00-09:29 shut
        counts[i] = 1
    counts[idx(9, 30)] = 6       # >= 50 %: resumed at 09:30
    counts[idx(10)] = 8          # < 90 %
    out = R.resumption(counts, NO_GAPS, BASE, DAY, at(6), at(10))
    assert out["status"] == "resumed"
    assert out["departures_resumed"].startswith("2025-01-03T09:30")
    assert out["gap_min"] == -30
    assert out["backlog_min"] == 30          # 10:30 is the first of two slots >= 90 %
    assert out["suppressed_slots"] == 5


def test_single_low_slot_is_not_a_stoppage():
    counts = [10] * R.N_SLOTS
    counts[idx(8)] = 2
    out = R.resumption(counts, NO_GAPS, BASE, DAY, at(6), at(10))
    assert out["status"] == "no_stoppage" and out["gap_min"] is None
    assert out["backlog_min"] == 0


def test_resumption_after_clearance_gives_positive_gap():
    counts = [10] * R.N_SLOTS
    for i in range(idx(8), idx(11)):
        counts[i] = 0
    out = R.resumption(counts, NO_GAPS, BASE, DAY, at(7), at(10))
    assert out["status"] == "resumed" and out["gap_min"] == 60


def test_data_gap_before_resumption_is_flagged():
    counts = [10] * R.N_SLOTS
    for i in range(idx(8), idx(9)):
        counts[i] = 0
    gaps = list(NO_GAPS)
    gaps[idx(9)] = True
    out = R.resumption(counts, gaps, BASE, DAY, at(7), at(10))
    assert out["status"] == "data_gap" and out["gap_min"] is None


def test_deterministic():
    counts = [10] * R.N_SLOTS
    counts[idx(8)] = counts[idx(8, 30)] = 1
    a = R.resumption(counts, NO_GAPS, BASE, DAY, at(6), at(10))
    assert a == R.resumption(counts, NO_GAPS, BASE, DAY, at(6), at(10))


def test_coverage_and_baseline_and_percentile():
    counts = [10] * R.N_SLOTS
    assert R.coverage_ok(counts, BASE, DAY, at(10))
    dead = [10 if i < idx(10) else 0 for i in range(R.N_SLOTS)]
    assert not R.coverage_ok(dead, BASE, DAY, at(10))
    pad = [0] * (R.N_SLOTS - 2)
    assert R.baseline([[1, None] + pad, [3, 4] + pad, [5, None] + pad])[:2] == [3.0, 4.0]
    assert R.percentile([1, 2, 3, 4], 50) == 2.5
    assert R.percentile([-120, -60, 0, 30], 25) == -75.0
    s = R.summarize([{"status": "resumed", "gap_min": g, "backlog_min": 0, "fog_throughput": 0.5}
                     for g in (-120, -60, 0, 300)])
    assert s["gap_median_min"] == -30.0 and s["gap_within_60_of_median"] == 2


class FakeClient:
    """Data exists from 2022-12-20 on."""

    def __init__(self):
        self.calls = 0

    def departures(self, begin, end):
        self.calls += 1
        day = dt.datetime.fromtimestamp(begin, dt.timezone.utc).date()
        return (200, [{"callsign": "IGO1", "firstSeen": begin + 60}]) if day >= dt.date(2022, 12, 20) else (404, [])


def test_find_earliest_binary_search_saves_and_never_repulls(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RAW_DIR", tmp_path)
    monkeypatch.setattr(P, "SLEEP_S", 0)
    c = FakeClient()
    earliest, probes = P.find_earliest(c, dt.date(2013, 1, 1), dt.date(2025, 12, 15))
    assert earliest == dt.date(2022, 12, 20)
    assert c.calls == len(probes) <= 16
    n = c.calls
    P.pull(dt.date(2025, 12, 15), c)  # saved during the search
    assert c.calls == n
    assert P.day_window(dt.date(2025, 1, 3))[1] - P.day_window(dt.date(2025, 1, 3))[0] == 86399


def test_fog_dates_most_recent_winter_first(tmp_path):
    csv = tmp_path / "fog.csv"
    csv.write_text("date,fog_at_check\n2023-01-05,True\n2025-01-02,True\n2024-12-30,True\n"
                   "2025-01-03,False\n2021-01-01,True\n", encoding="utf-8")
    got = P.fog_dates(csv, dt.date(2022, 12, 20))
    assert got == [dt.date(2024, 12, 30), dt.date(2025, 1, 2), dt.date(2023, 1, 5)]


@pytest.mark.parametrize("d,w", [(dt.date(2024, 11, 3), "2024-25"), (dt.date(2025, 2, 1), "2024-25"),
                                 (dt.date(2025, 6, 1), None)])
def test_winter_of(d, w):
    assert P._winter_of(d) == w
