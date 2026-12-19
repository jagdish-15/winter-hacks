"""Fog episodes (offline only: imports pandas). Definitions per SPEC.md §4.

* Fog present: visibility < threshold_m.
* Fog episode: consecutive observations below the threshold. It ends (fog cleared) at the first
  observation >= threshold that holds for `hold_min` minutes, i.e. every observation in
  (t, t + hold_min] is also >= threshold.
* Missing visibility rows are skipped (the last valid observation stands).
* A gap longer than `max_gap_min` inside an episode, or the end of the data, censors the episode:
  `cleared_at` is NaT, `censored` is True and `last_fog` is the last foggy observation seen.
* Episodes may run overnight into a second morning; they are not split at midnight.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

# IMD fog categories: dense fog = visibility 50–200 m, very dense < 50 m.
# "Fog present" starts from the upper edge of the dense band; tuned later and stored in MODEL#VIDP.
IMD_DENSE_FOG_M = 200
DEFAULT_FOG_THRESHOLD_M = IMD_DENSE_FOG_M
DEFAULT_HOLD_MIN = 30
DEFAULT_MAX_GAP_MIN = 180

EPISODE_COLUMNS = ["start", "cleared_at", "last_fog", "duration_min", "min_vis_m", "n_obs", "censored"]


def _empty_episodes() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="object") for c in EPISODE_COLUMNS})


def find_episodes(obs: pd.DataFrame, threshold_m: float = DEFAULT_FOG_THRESHOLD_M,
                  hold_min: int = DEFAULT_HOLD_MIN, max_gap_min: int = DEFAULT_MAX_GAP_MIN) -> pd.DataFrame:
    """Fog episodes from an observation frame with columns `time_ist`, `vis_m`.

    Returns one row per episode with columns:
      start         first observation below threshold
      cleared_at    first observation >= threshold that held `hold_min` minutes (NaT if censored)
      last_fog      last observation below threshold in the episode
      duration_min  (cleared_at - start) in minutes; for censored episodes (last_fog - start)
      min_vis_m     lowest visibility in the episode
      n_obs         number of foggy observations
      censored      True if the clearance was not observed (data gap or end of data)
    """
    clean = obs.dropna(subset=["vis_m"]).sort_values("time_ist", kind="mergesort")
    if clean.empty:
        return _empty_episodes()
    t = list(pd.to_datetime(clean["time_ist"]))
    v = clean["vis_m"].to_numpy(dtype=float)
    n = len(t)
    hold = dt.timedelta(minutes=hold_min)
    max_gap = dt.timedelta(minutes=max_gap_min)

    def holds(j: int) -> bool:
        """Observation j is >= threshold; does it stay clear for `hold`?"""
        k = j + 1
        confirmed = False
        while k < n and t[k] <= t[j] + hold:
            if v[k] < threshold_m:
                return False
            confirmed = True
            k += 1
        if confirmed:
            return True
        # No observation inside the hold window: accept if the next one (within max_gap) is still clear.
        if k < n and t[k] - t[j] <= max_gap:
            return bool(v[k] >= threshold_m)
        return False

    rows = []
    i = 0
    while i < n:
        if v[i] >= threshold_m:
            i += 1
            continue
        start = i
        last_fog = i
        cleared = None
        censored = False
        j = i + 1
        while j < n:
            if t[j] - t[j - 1] > max_gap:
                censored = True
                break
            if v[j] < threshold_m:
                last_fog = j
            elif holds(j):
                cleared = j
                break
            j += 1
        if cleared is None:
            censored = True
        fog_vis = v[start:(cleared if cleared is not None else j)]
        fog_vis = fog_vis[fog_vis < threshold_m]
        end_t = t[cleared] if cleared is not None else t[last_fog]
        rows.append({
            "start": t[start],
            "cleared_at": t[cleared] if cleared is not None else pd.NaT,
            "last_fog": t[last_fog],
            "duration_min": (end_t - t[start]).total_seconds() / 60.0,
            "min_vis_m": float(np.min(fog_vis)),
            "n_obs": int(len(fog_vis)),
            "censored": censored,
        })
        i = cleared if cleared is not None else j
    if not rows:
        return _empty_episodes()
    out = pd.DataFrame(rows, columns=EPISODE_COLUMNS)
    tz = t[0].tz
    for col in ("start", "cleared_at", "last_fog"):
        # keep a tz-aware dtype even when every value is NaT (e.g. all episodes censored)
        out[col] = pd.to_datetime(out[col], utc=True).dt.tz_convert(tz)
    return out


def winter_of(date: dt.date) -> str | None:
    """Winter label for a date in Nov–Feb, e.g. 2023-12-30 -> "2023-24", 2024-01-05 -> "2023-24"."""
    if date.month >= 11:
        return f"{date.year}-{(date.year + 1) % 100:02d}"
    if date.month <= 2:
        return f"{date.year - 1}-{date.year % 100:02d}"
    return None


def _at(day: dt.date, hhmm: str, tz) -> pd.Timestamp:
    h, m = (int(x) for x in hhmm.split(":"))
    return pd.Timestamp(dt.datetime(day.year, day.month, day.day, h, m)).tz_localize(tz)


def fog_mornings(obs: pd.DataFrame, episodes: pd.DataFrame | None = None,
                 threshold_m: float = DEFAULT_FOG_THRESHOLD_M,
                 window: tuple[str, str] = ("04:00", "12:00"),
                 check_at: str = "09:00", cleared_by: str = "12:00", lasts_past: str = "15:00",
                 hold_min: int = DEFAULT_HOLD_MIN, max_gap_min: int = DEFAULT_MAX_GAP_MIN) -> pd.DataFrame:
    """One row per winter (Nov–Feb) date whose morning `window` overlaps a fog episode.

    Columns: date, winter, month, fog_start, fog_cleared_at, last_fog, censored, duration_min,
    min_vis_m, fog_at_check (fog present at `check_at`), cleared_by_noon, lasted_past_1500.
    `cleared_by_noon` / `lasted_past_1500` refer to the episode covering `check_at` and are
    empty (NA) when there was no fog at `check_at` or the outcome is unknown (censored too early).
    Fields describe the longest-lasting episode overlapping the window (the one covering
    `check_at` if any).
    """
    if episodes is None:
        episodes = find_episodes(obs, threshold_m, hold_min, max_gap_min)
    cols = ["date", "winter", "month", "fog_start", "fog_cleared_at", "last_fog", "censored",
            "duration_min", "min_vis_m", "fog_at_check", "cleared_by_noon", "lasted_past_1500"]
    if episodes.empty:
        return pd.DataFrame(columns=cols)
    tz = pd.to_datetime(episodes["start"]).dt.tz

    # Episode "end" for overlap purposes: clearance time, or last foggy obs if censored.
    ep = episodes.copy()
    ep["end"] = ep["cleared_at"].where(ep["cleared_at"].notna(), ep["last_fog"])
    ep["end"] = pd.to_datetime(ep["end"])

    days = set()
    for s, e in zip(pd.to_datetime(ep["start"]), ep["end"]):
        d = s.date()
        while d <= e.date():
            days.add(d)
            d += dt.timedelta(days=1)

    rows = []
    for day in sorted(days):
        winter = winter_of(day)
        if winter is None:
            continue
        w0, w1 = _at(day, window[0], tz), _at(day, window[1], tz)
        chk = _at(day, check_at, tz)
        overlap = ep[(ep["start"] < w1) & ((ep["end"] > w0) | ((ep["end"] == w0) & ep["censored"]))]
        if overlap.empty:
            continue
        covering = overlap[(overlap["start"] <= chk) &
                           ((overlap["cleared_at"] > chk) |
                            (overlap["censored"] & (overlap["last_fog"] >= chk)))]
        fog_at_check = not covering.empty
        pick = covering.iloc[0] if fog_at_check else overlap.loc[overlap["duration_min"].idxmax()]

        cleared_by_noon = pd.NA
        lasted_past = pd.NA
        if fog_at_check:
            noon, late = _at(day, cleared_by, tz), _at(day, lasts_past, tz)
            if not pick["censored"]:
                cleared_by_noon = bool(pick["cleared_at"] <= noon)
                lasted_past = bool(pick["cleared_at"] > late)
            elif pick["last_fog"] > late:
                cleared_by_noon, lasted_past = False, True
            elif pick["last_fog"] > noon:
                cleared_by_noon = False
        rows.append({
            "date": day.isoformat(),
            "winter": winter,
            "month": day.month,
            "fog_start": pick["start"],
            "fog_cleared_at": pick["cleared_at"],
            "last_fog": pick["last_fog"],
            "censored": bool(pick["censored"]),
            "duration_min": pick["duration_min"],
            "min_vis_m": pick["min_vis_m"],
            "fog_at_check": fog_at_check,
            "cleared_by_noon": cleared_by_noon,
            "lasted_past_1500": lasted_past,
        })
    return pd.DataFrame(rows, columns=cols)
