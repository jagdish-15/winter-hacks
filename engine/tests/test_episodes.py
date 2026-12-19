import datetime as dt

import pandas as pd
import pytest

from rykn_engine.episodes import (DEFAULT_FOG_THRESHOLD_M, find_episodes, fog_mornings, winter_of)

TZ = "Asia/Kolkata"


def obs(series):
    """series: list of ("YYYY-MM-DD HH:MM" IST, vis_m or None)."""
    return pd.DataFrame({
        "time_ist": pd.to_datetime([s for s, _ in series]).tz_localize(TZ),
        "vis_m": pd.Series([v for _, v in series], dtype="float64"),
    })


def flag(x):
    """bool / numpy bool -> Python bool; NA -> None."""
    return None if pd.isna(x) else bool(x)


def ts(s):
    return pd.Timestamp(s, tz=TZ)


def half_hourly(day, start, values):
    t0 = dt.datetime.fromisoformat(f"{day} {start}")
    return [((t0 + dt.timedelta(minutes=30 * i)).strftime("%Y-%m-%d %H:%M"), v) for i, v in enumerate(values)]


def test_default_threshold_is_imd_dense_fog_band():
    assert DEFAULT_FOG_THRESHOLD_M == 200


def test_simple_episode_clears_at_first_obs_that_holds():
    o = obs(half_hourly("2025-12-30", "05:00", [800, 150, 100, 50, 150, 300, 500, 1000]))
    ep = find_episodes(o)
    assert len(ep) == 1
    e = ep.iloc[0]
    assert e["start"] == ts("2025-12-30 05:30")
    assert e["cleared_at"] == ts("2025-12-30 07:30")
    assert e["last_fog"] == ts("2025-12-30 07:00")
    assert e["duration_min"] == 120
    assert e["min_vis_m"] == 50
    assert e["n_obs"] == 4
    assert not e["censored"]


def test_brief_lift_that_does_not_hold_30_min_does_not_end_episode():
    # 07:00 lifts to 400 m but 07:30 is back to 100 m -> episode continues; clears 08:30.
    o = obs(half_hourly("2025-12-30", "06:00", [100, 150, 400, 100, 150, 600, 800, 1200]))
    ep = find_episodes(o)
    assert len(ep) == 1
    assert ep.iloc[0]["cleared_at"] == ts("2025-12-30 08:30")


def test_speci_inside_hold_window_breaks_hold():
    o = obs([("2025-12-30 08:00", 100), ("2025-12-30 08:30", 300), ("2025-12-30 08:45", 150),
             ("2025-12-30 09:00", 300), ("2025-12-30 09:30", 400), ("2025-12-30 10:00", 600)])
    ep = find_episodes(o)
    assert len(ep) == 1
    assert ep.iloc[0]["cleared_at"] == ts("2025-12-30 09:00")


def test_threshold_argument():
    o = obs(half_hourly("2025-12-30", "06:00", [300, 450, 600, 800, 1000]))
    assert find_episodes(o).empty
    ep = find_episodes(o, threshold_m=500)
    assert len(ep) == 1
    assert ep.iloc[0]["cleared_at"] == ts("2025-12-30 07:00")


def test_fog_never_clears_in_data_is_censored():
    o = obs(half_hourly("2025-12-30", "05:00", [100] * 10))
    ep = find_episodes(o)
    assert len(ep) == 1
    e = ep.iloc[0]
    assert e["censored"]
    assert pd.isna(e["cleared_at"])
    assert e["last_fog"] == ts("2025-12-30 09:30")
    assert e["duration_min"] == 270


def test_clear_obs_at_end_of_data_cannot_confirm_hold():
    o = obs(half_hourly("2025-12-30", "05:00", [100, 100, 300]))
    e = find_episodes(o).iloc[0]
    assert e["censored"]


def test_long_gap_censors_episode():
    o = obs([("2025-12-30 05:00", 100), ("2025-12-30 05:30", 100),
             ("2025-12-30 10:00", 1000), ("2025-12-30 10:30", 2000)])
    ep = find_episodes(o)
    assert len(ep) == 1
    assert ep.iloc[0]["censored"]
    assert ep.iloc[0]["last_fog"] == ts("2025-12-30 05:30")


def test_missing_observations_are_skipped():
    o = obs(half_hourly("2025-12-30", "05:00", [100, None, 100, None, 400, 600]))
    ep = find_episodes(o)
    assert len(ep) == 1
    assert ep.iloc[0]["cleared_at"] == ts("2025-12-30 07:00")
    assert ep.iloc[0]["n_obs"] == 2


def test_overnight_fog_into_second_morning_is_one_episode():
    vals = [1000, 150] + [100] * 28 + [500, 800]  # 21:00 day 1 -> 13:00 day 2
    o = obs(half_hourly("2025-12-29", "21:00", vals))
    ep = find_episodes(o)
    assert len(ep) == 1
    e = ep.iloc[0]
    assert e["start"] == ts("2025-12-29 21:30")
    assert e["cleared_at"] == ts("2025-12-30 12:00")
    assert e["duration_min"] == 870


def test_two_episodes_same_day():
    o = obs(half_hourly("2025-12-30", "05:00", [100, 400, 500, 150, 100, 800, 900]))
    ep = find_episodes(o)
    assert len(ep) == 2
    assert list(ep["cleared_at"]) == [ts("2025-12-30 05:30"), ts("2025-12-30 07:30")]


def test_empty_and_clear_inputs():
    assert find_episodes(obs([])).empty
    assert find_episodes(obs(half_hourly("2025-12-30", "05:00", [5000, 6000]))).empty


def test_winter_of():
    assert winter_of(dt.date(2023, 12, 30)) == "2023-24"
    assert winter_of(dt.date(2024, 1, 5)) == "2023-24"
    assert winter_of(dt.date(2024, 11, 1)) == "2024-25"
    assert winter_of(dt.date(1999, 2, 28)) == "1998-99"
    assert winter_of(dt.date(2024, 3, 1)) is None


def test_fog_mornings_outcomes():
    series = (
        # Day 1: fog at 09:00, clears 11:00 -> cleared by noon.
        half_hourly("2025-12-01", "06:00", [100] * 10 + [600, 800, 900])
        # Day 2: fog at 09:00, lasts until 16:00 -> past 15:00.
        + half_hourly("2025-12-02", "06:00", [100] * 20 + [600, 800])
        # Day 3: fog 05:00-07:00 only -> fog morning, but not at 09:00.
        + half_hourly("2025-12-03", "05:00", [100] * 4 + [600] * 10)
        # Day 4: fog at 09:00, clears 13:00 -> neither.
        + half_hourly("2025-12-04", "06:00", [100] * 14 + [600, 800])
        # Day 5: clear morning.
        + half_hourly("2025-12-05", "06:00", [3000] * 10)
    )
    fm = fog_mornings(obs(series)).set_index("date")
    assert list(fm.index) == ["2025-12-01", "2025-12-02", "2025-12-03", "2025-12-04"]
    assert fm.loc["2025-12-01", "fog_at_check"] and flag(fm.loc["2025-12-01", "cleared_by_noon"]) is True
    assert flag(fm.loc["2025-12-01", "lasted_past_1500"]) is False
    assert flag(fm.loc["2025-12-02", "lasted_past_1500"]) is True
    assert flag(fm.loc["2025-12-02", "cleared_by_noon"]) is False
    assert not fm.loc["2025-12-03", "fog_at_check"]
    assert pd.isna(fm.loc["2025-12-03", "cleared_by_noon"])
    assert flag(fm.loc["2025-12-04", "cleared_by_noon"]) is False
    assert flag(fm.loc["2025-12-04", "lasted_past_1500"]) is False
    assert set(fm["winter"]) == {"2025-26"}


def test_fog_mornings_censored_after_1500_counts_as_lasting():
    series = half_hourly("2026-01-10", "06:00", [100] * 20)  # data ends 15:30, still foggy
    fm = fog_mornings(obs(series))
    row = fm.iloc[0]
    assert row["censored"]
    assert flag(row["lasted_past_1500"]) is True and flag(row["cleared_by_noon"]) is False


def test_fog_mornings_skip_non_winter_months():
    series = half_hourly("2025-03-10", "06:00", [100] * 6 + [800, 900])
    assert fog_mornings(obs(series)).empty


def test_find_episodes_deterministic():
    o = obs(half_hourly("2025-12-30", "05:00", [800, 150, 100, 400, 600]))
    pd.testing.assert_frame_equal(find_episodes(o), find_episodes(o))
