"""METAR parsing (offline only: imports pandas).

Turns raw METAR text into a tidy observation table:

    time_ist (tz-aware Asia/Kolkata) | vis_m (float, NaN when missing) | raw

Visibility forms handled:
  * 4-digit metres            "0150", "0800NDV", "9999" (9999 -> 10000)
  * CAVOK                     -> 10000
  * missing                   "////" or NIL report -> NaN
  * statute miles             "10SM", "1/2SM", "1 1/2SM", "M1/4SM", "P6SM"
Directional minimum-visibility groups ("0800SW") after the prevailing group are ignored,
as are RVR groups ("R28/0400N") and anything after TEMPO / BECMG / NOSIG / RMK.
"""
from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path
from typing import Iterable

import pandas as pd

IST = "Asia/Kolkata"
CAVOK_M = 10000
MAX_VIS_M = 10000
METRES_PER_SM = 1609.344

_TIME_RE = re.compile(r"^\d{6}Z$")
_WIND_RE = re.compile(r"^(VRB|\d{3}|///)(\d{2,3}|//)(G\d{2,3})?(KT|MPS|KMH)$")
_WIND_VAR_RE = re.compile(r"^\d{3}V\d{3}$")
_METRES_RE = re.compile(r"^(\d{4})(NDV)?$")
_SM_RE = re.compile(r"^([MP])?(\d+/\d+|\d+)SM$")
_INT_RE = re.compile(r"^\d$")
_STOP = {"TEMPO", "BECMG", "NOSIG", "RMK", "FCST", "INTER"}


def _sm_to_m(whole: int, frac: str | None) -> float:
    miles = Fraction(whole)
    if frac:
        miles += Fraction(frac)
    return float(round(float(miles) * METRES_PER_SM))


def parse_visibility(metar: str | None) -> float | None:
    """Prevailing visibility in metres from one raw METAR string; None when missing/unparseable."""
    if not metar or not isinstance(metar, str):
        return None
    tokens = metar.replace("=", " ").split()
    if "NIL" in tokens:
        return None
    # Start scanning after the day-time group if present (skips "METAR VIDP 300830Z").
    start = 0
    for idx, tok in enumerate(tokens):
        if _TIME_RE.match(tok):
            start = idx + 1
            break
    prev = None
    for tok in tokens[start:]:
        if tok in _STOP:
            break
        if tok in ("AUTO", "COR") or _WIND_RE.match(tok) or _WIND_VAR_RE.match(tok):
            prev = tok
            continue
        if tok == "CAVOK":
            return float(CAVOK_M)
        if tok == "////":
            return None
        m = _METRES_RE.match(tok)
        if m:
            v = int(m.group(1))
            return float(MAX_VIS_M if v >= 9999 else v)
        m = _SM_RE.match(tok)
        if m:
            # "M" (less than) / "P" (more than) qualifiers: use the stated value.
            value = m.group(2)
            if "/" in value:
                whole = int(prev) if prev is not None and _INT_RE.match(prev) else 0
                metres = _sm_to_m(whole, value)
            else:
                metres = _sm_to_m(int(value), None)
            return float(min(metres, MAX_VIS_M))
        prev = tok
    return None


def parse_metar_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Parse a frame with columns `valid` (UTC "YYYY-MM-DD HH:MM") and `metar`.

    Returns columns time_ist, vis_m, raw; sorted by time, one row per timestamp
    (the last report wins when a METAR and SPECI share a minute).
    """
    if df.empty:
        return pd.DataFrame({"time_ist": pd.Series([], dtype=f"datetime64[ns, {IST}]"),
                             "vis_m": pd.Series([], dtype="float64"),
                             "raw": pd.Series([], dtype="object")})
    times = pd.to_datetime(df["valid"], utc=True, format="mixed").dt.tz_convert(IST)
    raw = df["metar"].astype("string").fillna("").str.strip()
    vis = [parse_visibility(s) for s in raw]
    out = pd.DataFrame({
        "time_ist": times.values,
        "vis_m": pd.Series(vis, dtype="float64").values,
        "raw": raw.astype(object).values,
    })
    out["time_ist"] = pd.to_datetime(out["time_ist"], utc=True).dt.tz_convert(IST)
    out = out.sort_values("time_ist", kind="mergesort")
    out = out.drop_duplicates("time_ist", keep="last").reset_index(drop=True)
    return out


def parse_metar_rows(rows: Iterable[dict]) -> pd.DataFrame:
    """Same as parse_metar_frame for an iterable of {"valid": ..., "metar": ...} dicts."""
    return parse_metar_frame(pd.DataFrame(list(rows), columns=["valid", "metar"]))


def load_metar(path: str | Path, native_only: bool = False) -> pd.DataFrame:
    """Load data/raw/vidp_metar.csv (from pipeline/metar/download.py) and parse it.

    native_only=True drops IEM-synthesised reports (see `drop_synthetic`).
    """
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    out = parse_metar_frame(df[["valid", "metar"]])
    return drop_synthetic(out) if native_only else out


# IEM back-fills old years with reports reconstructed from NOAA ISD ("RMK ... IEM_DS3505").
# They are hourly, US-style (visibility in statute miles, 1/8 SM = 201 m resolution) and
# interleave with real METARs, which breaks fog thresholds around 200 m. Use real METARs only.
SYNTHETIC_MARKER = "IEM_DS3505"


def drop_synthetic(obs: pd.DataFrame) -> pd.DataFrame:
    """Remove IEM-synthesised (NOAA ISD / DS3505) reports, keeping the real METAR/SPECI ones."""
    mask = obs["raw"].astype(str).str.contains(SYNTHETIC_MARKER, regex=False)
    return obs.loc[~mask].reset_index(drop=True)
