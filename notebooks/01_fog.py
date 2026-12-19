"""01_fog — fog mornings at Delhi (VIDP) + go/no-go Test 1.

Run from repo root (after `python pipeline/metar/download.py`):
    python notebooks/01_fog.py [--threshold 200]

Outputs
  data/model/fog_days.csv     one row per winter morning (Nov–Feb) with fog between 04:00 and 12:00 IST
  data/model/test1.json       Test 1 numbers (per winter + overall)
  stdout                      Test 1 as a markdown table (pasted into notebooks/GO_NO_GO.md)

Test 1: among mornings with fog at 09:00 IST, share cleared by 12:00 vs lasting past 15:00.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "engine"))

import pandas as pd  # noqa: E402

from rykn_engine.episodes import DEFAULT_FOG_THRESHOLD_M, find_episodes, fog_mornings, winter_of  # noqa: E402
from rykn_engine.metar import load_metar  # noqa: E402

RAW = REPO / "data" / "raw" / "vidp_metar.csv"
OUT_DAYS = REPO / "data" / "model" / "fog_days.csv"
OUT_TEST1 = REPO / "data" / "model" / "test1.json"


def pct(a: int, b: int) -> float | None:
    return round(100.0 * a / b, 1) if b else None


def winter_coverage(obs: pd.DataFrame) -> pd.DataFrame:
    """Per winter: days with obs, and morning coverage = valid obs 05:00-12:59 IST / (days * 16 half-hours)."""
    o = obs.dropna(subset=["vis_m"]).copy()
    o["date"] = o["time_ist"].dt.date
    o["winter"] = o["date"].map(winter_of)
    o = o.dropna(subset=["winter"])
    g = o.groupby("winter").agg(days=("date", "nunique"))
    morning = o[o["time_ist"].dt.hour.between(5, 12)].groupby("winter").size()
    g["morning_coverage"] = (morning / (g["days"] * 16)).clip(upper=1.0).round(2)
    return g


def test1_table(days: pd.DataFrame, cov: pd.DataFrame) -> pd.DataFrame:
    at9 = days[days["fog_at_check"]].copy()
    rows = []
    for winter, g in list(at9.groupby("winter")) + [("ALL", at9)]:
        n = len(g)
        cleared = int((g["cleared_by_noon"] == True).sum())  # noqa: E712
        past = int((g["lasted_past_1500"] == True).sum())  # noqa: E712
        middle = int(((g["cleared_by_noon"] == False) & (g["lasted_past_1500"] == False)).sum())  # noqa: E712
        unknown = n - cleared - past - middle
        sub = days if winter == "ALL" else days[days["winter"] == winter]
        rows.append({
            "winter": winter,
            "days_with_obs": int(cov["days"].sum()) if winter == "ALL" else int(cov.loc[winter, "days"]),
            "fog_mornings": len(sub),
            "fog_at_0900": n,
            "cleared_by_1200": cleared,
            "cleared_12_15": middle,
            "past_1500": past,
            "unknown": unknown,
            "pct_cleared_by_1200": pct(cleared, n - unknown),
            "pct_past_1500": pct(past, n - unknown),
        })
    return pd.DataFrame(rows)


def to_markdown(df: pd.DataFrame) -> str:
    cells = [[("" if pd.isna(v) else str(v)) for v in row] for row in df.itertuples(index=False)]
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(r) + " |" for r in cells]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=DEFAULT_FOG_THRESHOLD_M)
    ap.add_argument("--min-coverage", type=float, default=0.75,
                    help="min share of 05:00-12:59 half-hours with a real METAR for a winter to count")
    ap.add_argument("--min-days", type=int, default=100, help="min days with obs (drops the in-progress winter)")
    args = ap.parse_args(argv)

    if not RAW.exists():
        print(f"missing {RAW}; run pipeline/metar/download.py first", file=sys.stderr)
        return 1
    all_obs = load_metar(RAW)
    obs = load_metar(RAW, native_only=True)
    print(f"{len(all_obs)} reports; {len(all_obs) - len(obs)} IEM-synthesised (ISD/DS3505) dropped; "
          f"{obs['vis_m'].isna().sum()} real reports without visibility")

    cov = winter_coverage(obs)
    keep = cov[(cov["morning_coverage"] >= args.min_coverage) & (cov["days"] >= args.min_days)]
    print("winter coverage (real METARs):")
    print(cov.assign(used=cov.index.isin(keep.index)).to_string())

    episodes = find_episodes(obs, threshold_m=args.threshold)
    days = fog_mornings(obs, episodes, threshold_m=args.threshold)
    days = days[days["winter"].isin(keep.index)].reset_index(drop=True)
    print(f"{len(episodes)} fog episodes (< {args.threshold:g} m); "
          f"{len(days)} fog mornings in {len(keep)} usable winters")

    OUT_DAYS.parent.mkdir(parents=True, exist_ok=True)
    out = days.copy()
    for c in ("fog_start", "fog_cleared_at", "last_fog"):
        out[c] = pd.to_datetime(out[c]).dt.strftime("%Y-%m-%dT%H:%M%z").str.replace(r"(\d{2})(\d{2})$", r"\1:\2",
                                                                                   regex=True)
    out.to_csv(OUT_DAYS, index=False)
    print(f"wrote {OUT_DAYS}")

    table = test1_table(days, keep)
    OUT_TEST1.write_text(json.dumps({
        "threshold_m": args.threshold,
        "winters_used": list(keep.index),
        "definition": "Among winter (Nov-Feb) mornings with fog (< threshold) at 09:00 IST: "
                      "share whose episode cleared (held >= 30 min) by 12:00 vs lasted past 15:00. "
                      "Real METARs only; winters with morning coverage >= "
                      f"{args.min_coverage} and >= {args.min_days} days. "
                      "Percentages exclude mornings with unknown outcome (data gap).",
        "source": "data/raw/vidp_metar.csv (IEM ASOS/METAR archive, VIDP)",
        "rows": table.to_dict(orient="records"),
    }, indent=2, default=str), encoding="utf-8")
    print(f"wrote {OUT_TEST1}\n")
    print(to_markdown(table))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
