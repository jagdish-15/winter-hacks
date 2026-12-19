"""Departures resumed after fog (SPEC §4) + go/no-go Test 2.

Inputs
  data/departures/raw/<date>.json   OpenSky VIDP departures, one UTC day each (pipeline/opensky/pull.py)
  data/departures/plan.json         which saved days are the clear-day baseline ("kind": "clear")
  data/raw/vidp_metar.csv           VIDP METARs (fog episodes at each threshold; outage check)
  data/model/fog_days.csv           fog-at-09:00 mornings (< 200 m) — which saved days are fog days

Outputs
  data/departures/slots.json        30-min IST slot counts per day + clear-day median per slot
  data/departures/resumption.json   per fog day and threshold: fog cleared, departures resumed, gap, backlog
  stdout                            Test 2 markdown tables (pasted into notebooks/GO_NO_GO.md)

Definitions (all times IST; slots are 30 min starting 05:30 = 00:00 UTC, index 0..47)
  departures        rows whose callsign starts with a passenger-airline prefix (PREFIXES); firstSeen ≈ take-off.
  baseline[s]       median count in slot s over the clear days (data-gap slots ignored).
  eligible slot     baseline >= MIN_BASELINE (skips the quiet night slots).
  data-gap slot     zero departures from *any* operator while visibility >= 200 m. Delhi departs down to
                    RVR 125 m (CAT III), so an empty half-hour in clear air is an ADS-B receiver outage,
                    not operations. Gap slots are masked (never counted as suppressed or resumed).
  coverage_ok       departures from fog clearance (< 200 m) to 16:00 >= 50 % of baseline for those slots
                    (drops days whose feed dies partway, e.g. the first day OpenSky has, 2022-12-20).
  low slot          eligible, non-gap slot with departures < 50 % of baseline.
  stoppage          a run of >= 2 consecutive low slots (1 h) that starts inside the fog episode. A single
                    low half-hour is noise: it happens on 5 of 20 clear days; a 1-hour run on none.
  departures resumed  SPEC §4 "first slot with departures >= 50 % of the clear-day median", taken after the
                    last stoppage that starts before the fog cleared. No stoppage =
                    "no_stoppage": departures never fell below half of normal, so nothing to resume.
  gap               departures resumed − fog cleared (minutes; negative = resumed while still foggy).
  backlog cleared   first slot from resumption (or from fog clearance on no-stoppage days) where this slot
                    and the next both have departures >= 90 % of baseline; reported as minutes after fog cleared.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "engine"))

RAW_DIR = REPO / "data" / "departures" / "raw"
PLAN = REPO / "data" / "departures" / "plan.json"
METAR = REPO / "data" / "raw" / "vidp_metar.csv"
FOG_DAYS = REPO / "data" / "model" / "fog_days.csv"
OUT_SLOTS = REPO / "data" / "departures" / "slots.json"
OUT_RES = REPO / "data" / "departures" / "resumption.json"

# Indian scheduled passenger airlines (ICAO prefixes). QPA kept for safety; Akasa files as AKJ.
PREFIXES = ("IGO", "AIC", "AXB", "SEJ", "AKJ", "QPA", "VTI", "IAD", "GOW", "LLR")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SLOT_MIN = 30
N_SLOTS = 48
RESUME_FRAC = 0.5
BACKLOG_FRAC = 0.9
MIN_BASELINE = 4.0
MIN_RUN = 2  # a stoppage is >= 2 consecutive low slots (1 h); single low slots occur on 5/20 clear days
OUTAGE_VIS_M = 200.0
COVERAGE_FRAC = 0.5
COVERAGE_UNTIL = dt.time(16, 0)
THRESHOLDS = (200, 500, 1000)
AIRLINE_GROUPS = {"IndiGo": ("IGO",), "Air India (+Vistara)": ("AIC", "VTI"),
                  "Air India Express (+AIX Connect)": ("AXB", "IAD"), "SpiceJet": ("SEJ",), "Akasa": ("AKJ", "QPA")}


# ---------------------------------------------------------------- slots
def day_start(date: dt.date) -> dt.datetime:
    """Slot 0 start: 00:00 UTC = 05:30 IST on `date`."""
    return dt.datetime(date.year, date.month, date.day, tzinfo=dt.timezone.utc).astimezone(IST)


def slot_start(date: dt.date, i: int) -> dt.datetime:
    return day_start(date) + dt.timedelta(minutes=SLOT_MIN * i)


def slot_of(date: dt.date, t: dt.datetime) -> int:
    """Index of the slot containing t (may be < 0 or >= N_SLOTS)."""
    return math.floor((t - day_start(date)).total_seconds() / (SLOT_MIN * 60))


def slot_labels() -> list[str]:
    return [(dt.datetime(2000, 1, 1, 5, 30) + dt.timedelta(minutes=SLOT_MIN * i)).strftime("%H:%M")
            for i in range(N_SLOTS)]


def slot_counts(flights: list[dict], date: dt.date, prefixes: tuple[str, ...] | None = PREFIXES) -> list[int]:
    """Departures per 30-min slot; prefixes=None counts every operator."""
    counts = [0] * N_SLOTS
    t0 = day_start(date).timestamp()
    for f in flights:
        cs = (f.get("callsign") or "").strip().upper()
        if prefixes is not None and cs[:3] not in prefixes:
            continue
        i = int((f["firstSeen"] - t0) // (SLOT_MIN * 60))
        if 0 <= i < N_SLOTS:
            counts[i] += 1
    return counts


def _median(xs: list[float]) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return float(xs[m]) if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2.0


def percentile(xs: list[float], q: float) -> float | None:
    """Linear-interpolated percentile (numpy default), q in [0, 100]."""
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return float(xs[lo] + (xs[hi] - xs[lo]) * (k - lo))


def baseline(days: list[list[int | None]]) -> list[float | None]:
    """Per-slot median over days; None entries (data gaps) are ignored."""
    return [_median([d[i] for d in days]) for i in range(N_SLOTS)]


def gap_slots(all_counts: list[int], vis_by_slot: list[float | None]) -> list[bool]:
    """Slot is a receiver outage: no departures at all while visibility >= OUTAGE_VIS_M."""
    return [c == 0 and v is not None and v >= OUTAGE_VIS_M for c, v in zip(all_counts, vis_by_slot)]


def eligible(base: list[float | None], i: int) -> bool:
    return 0 <= i < N_SLOTS and base[i] is not None and base[i] >= MIN_BASELINE


# ---------------------------------------------------------------- one day
def resumption(counts: list[int], gaps: list[bool], base: list[float | None], date: dt.date,
               fog_start: dt.datetime, cleared: dt.datetime) -> dict:
    """Departures resumed / backlog for one fog episode. Times are tz-aware datetimes."""
    first = max(slot_of(date, fog_start), 0)
    last = slot_of(date, cleared - dt.timedelta(minutes=1))  # last slot that starts before clearance
    fog_slots = [i for i in range(first, min(last, N_SLOTS - 1) + 1) if eligible(base, i) and not gaps[i]]
    low = [eligible(base, i) and not gaps[i] and counts[i] < RESUME_FRAC * base[i] for i in range(N_SLOTS)]
    suppressed = []  # slots in runs of >= MIN_RUN low slots that start inside the fog episode
    i = first
    while i < N_SLOTS:
        if not low[i]:
            i += 1
            continue
        j = i
        while j + 1 < N_SLOTS and low[j + 1]:
            j += 1
        if j - i + 1 >= MIN_RUN and i <= last:
            suppressed += list(range(i, j + 1))
        i = j + 1
    fog_ratio = (sum(counts[i] for i in fog_slots) / sum(base[i] for i in fog_slots)) if fog_slots else None
    want = sum(base[i] for i in fog_slots)
    deficit = None if not fog_slots else max(want - sum(counts[i] for i in fog_slots), 0.0) / (want / (SLOT_MIN * len(fog_slots)))
    out = {"suppressed_slots": len(suppressed), "fog_slots": len(fog_slots),
           "fog_throughput": None if fog_ratio is None else round(fog_ratio, 3),
           "deficit_min": None if deficit is None else round(deficit),
           "departures_resumed": None, "gap_min": None, "backlog_cleared": None, "backlog_min": None}

    resumed = None
    if not suppressed:
        out["status"] = "no_stoppage"
    else:
        for i in range(max(suppressed) + 1, N_SLOTS):
            if gaps[i]:
                out["status"] = "data_gap"
                break
            if eligible(base, i) and counts[i] >= RESUME_FRAC * base[i]:
                resumed = i
                out["status"] = "resumed"
                break
        else:
            out["status"] = "not_resumed"
    if resumed is not None:
        t = slot_start(date, resumed)
        out["departures_resumed"] = t.isoformat(timespec="minutes")
        out["gap_min"] = round((t - cleared).total_seconds() / 60.0)
    if out["status"] in ("data_gap", "not_resumed"):
        return out

    ref = resumed if resumed is not None else max(slot_of(date, cleared), 0)
    if resumed is None and slot_start(date, ref) < cleared:
        ref += 1  # first slot starting at/after clearance
    for s in range(ref, N_SLOTS - 1):
        if gaps[s] or gaps[s + 1]:
            out["status_backlog"] = "data_gap"
            break
        if not (eligible(base, s) and eligible(base, s + 1)):
            continue
        if counts[s] >= BACKLOG_FRAC * base[s] and counts[s + 1] >= BACKLOG_FRAC * base[s + 1]:
            t = slot_start(date, s)
            out["backlog_cleared"] = t.isoformat(timespec="minutes")
            out["backlog_min"] = round((t - cleared).total_seconds() / 60.0)
            break
    return out


def coverage_ok(counts: list[int], base: list[float | None], date: dt.date, frm: dt.datetime) -> bool:
    """Departures from `frm` to 16:00 (at least 3 h) >= COVERAGE_FRAC of baseline."""
    until = max(dt.datetime.combine(date, COVERAGE_UNTIL, IST), frm + dt.timedelta(hours=3))
    idx = [i for i in range(max(slot_of(date, frm), 0), min(slot_of(date, until), N_SLOTS))
           if base[i] is not None]
    want = sum(base[i] for i in idx)
    return want > 0 and sum(counts[i] for i in idx) >= COVERAGE_FRAC * want


def summarize(rows: list[dict]) -> dict:
    usable = [r for r in rows if r["status"] in ("resumed", "no_stoppage", "not_resumed")]
    gaps = [r["gap_min"] for r in rows if r["status"] == "resumed"]
    back = [r["backlog_min"] for r in usable if r.get("backlog_min") is not None]
    thr = [r["fog_throughput"] for r in usable if r.get("fog_throughput") is not None]
    dfc = [r["deficit_min"] for r in usable if r.get("deficit_min") is not None]
    med = percentile(gaps, 50)
    s = {
        "fog_days_pulled": len(rows),
        "usable": len(usable),
        "stoppage_days": len(gaps) + sum(r["status"] == "not_resumed" for r in rows),
        "no_stoppage_days": sum(r["status"] == "no_stoppage" for r in rows),
        "excluded": {k: sum(r["status"] == k for r in rows)
                     for k in ("no_data", "not_fog_at_0900", "censored", "coverage", "data_gap", "not_resumed")},
        "gap_n": len(gaps),
        "gap_median_min": med,
        "gap_p25_min": percentile(gaps, 25),
        "gap_p75_min": percentile(gaps, 75),
        "gap_iqr_min": None if not gaps else percentile(gaps, 75) - percentile(gaps, 25),
        "gap_p90_min": percentile(gaps, 90),
        "gap_min_min": min(gaps) if gaps else None,
        "gap_max_min": max(gaps) if gaps else None,
        "gap_within_60_of_median": None if med is None else sum(abs(g - med) <= 60 for g in gaps),
        "backlog_n": len(back),
        "backlog_median_min": percentile(back, 50),
        "backlog_p75_min": percentile(back, 75),
        "backlog_p90_min": percentile(back, 90),
        "backlog_max_min": max(back) if back else None,
        "fog_throughput_median": percentile(thr, 50),
        "fog_throughput_p10": percentile(thr, 10),
        "deficit_median_min": percentile(dfc, 50),
        "deficit_p90_min": percentile(dfc, 90),
    }
    return s


# ---------------------------------------------------------------- pipeline
def _load_raw(date: dt.date) -> dict:
    return json.loads((RAW_DIR / f"{date.isoformat()}.json").read_text(encoding="utf-8"))


def _vis_by_slot(obs, date: dt.date) -> list[float | None]:
    """Min visibility of reports inside each slot; if none, the last report before the slot (within 2 h)."""
    pts = [(t.to_pydatetime(), float(v)) for t, v in zip(obs["time_ist"], obs["vis_m"])]
    out: list[float | None] = []
    for i in range(N_SLOTS):
        a = slot_start(date, i)
        b = a + dt.timedelta(minutes=SLOT_MIN)
        inside = [v for t, v in pts if a <= t < b]
        if inside:
            out.append(min(inside))
            continue
        before = [v for t, v in pts if a - dt.timedelta(hours=2) <= t < a]
        out.append(before[-1] if before else None)
    return out


def _iso(ts) -> str | None:
    import pandas as pd
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).isoformat(timespec="minutes")


def run(prefixes: tuple[str, ...] = PREFIXES, thresholds=THRESHOLDS) -> dict:
    import pandas as pd
    from rykn_engine.episodes import find_episodes, fog_mornings
    from rykn_engine.metar import load_metar

    saved = sorted(dt.date.fromisoformat(p.stem) for p in RAW_DIR.glob("*.json"))
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    clear = sorted(dt.date.fromisoformat(p["date"]) for p in plan if p["kind"] == "clear")
    fd = pd.read_csv(FOG_DAYS, dtype={"date": str})
    fog_set = set(fd.loc[fd["fog_at_check"].astype(str) == "True", "date"])
    fog = [d for d in saved if d.isoformat() in fog_set]

    obs = load_metar(METAR, native_only=True).dropna(subset=["vis_m"])
    obs = obs[obs["time_ist"].dt.date.isin({d for d in fog + clear}
                                           | {d - dt.timedelta(days=1) for d in fog}
                                           | {d + dt.timedelta(days=1) for d in fog + clear})]
    obs = obs.reset_index(drop=True)

    days: dict[str, dict] = {}
    for d in fog + clear:
        raw = _load_raw(d)
        counts = slot_counts(raw["flights"], d, prefixes)
        gaps = gap_slots(slot_counts(raw["flights"], d, None), _vis_by_slot(obs, d))
        days[d.isoformat()] = {"kind": "clear" if d in clear else "fog", "status": raw["status"],
                               "counts": counts, "gap_slots": [i for i, g in enumerate(gaps) if g],
                               "total": sum(counts)}

    def masked(rec):
        g = set(rec["gap_slots"])
        return [None if i in g else c for i, c in enumerate(rec["counts"])]

    # Baseline: median over clear days; drop clear days whose feed covers < 50 % of the first-pass baseline.
    base0 = baseline([masked(days[d.isoformat()]) for d in clear])
    clear_ok = []
    for d in clear:
        rec = days[d.isoformat()]
        rec["coverage_ok"] = coverage_ok(rec["counts"], base0, d,
                                         dt.datetime.combine(d, dt.time(5, 30), IST).replace(tzinfo=IST))
        if rec["coverage_ok"]:
            clear_ok.append(d)
    base = baseline([masked(days[d.isoformat()]) for d in clear_ok])

    probes = REPO / "data" / "departures" / "earliest_probes.json"
    earliest = (dt.date.fromisoformat(json.loads(probes.read_text(encoding="utf-8"))["earliest"])
                if probes.exists() else None)
    episodes = {thr: fog_mornings(obs, find_episodes(obs, threshold_m=thr), threshold_m=thr).set_index("date")
                for thr in thresholds}
    ep200 = episodes.get(200)
    result = {}
    for thr in thresholds:
        rows = []
        em = episodes[thr]
        for d in fog:
            rec = days[d.isoformat()]
            row = {"date": d.isoformat(), "threshold_m": thr, "total_departures": rec["total"]}
            key = d.isoformat()
            if rec["status"] != 200 or (earliest and d < earliest):
                rows.append({**row, "status": "no_data"})
                continue
            if key not in em.index or not bool(em.loc[key, "fog_at_check"]):
                rows.append({**row, "status": "not_fog_at_0900"})
                continue
            e = em.loc[key]
            row.update({"fog_start": _iso(e["fog_start"]), "fog_cleared_at": _iso(e["fog_cleared_at"]),
                        "min_vis_m": float(e["min_vis_m"])})
            cleared = e["fog_cleared_at"]
            if bool(e["censored"]) or pd.isna(cleared) or cleared.hour >= 18 or cleared.date() != d:
                rows.append({**row, "status": "censored"})
                continue
            # Coverage is a feed property: judged from the dense-fog (< 200 m) clearance, same for every threshold.
            c200 = ep200.loc[key, "fog_cleared_at"] if ep200 is not None and key in ep200.index else cleared
            c200 = cleared if pd.isna(c200) else c200
            if not coverage_ok(rec["counts"], base, d, c200.to_pydatetime()):
                rows.append({**row, "status": "coverage"})
                continue
            gaps = [i in set(rec["gap_slots"]) for i in range(N_SLOTS)]
            res = resumption(rec["counts"], gaps, base, d, e["fog_start"].to_pydatetime(), cleared.to_pydatetime())
            rows.append({**row, **res})
        result[str(thr)] = {"summary": summarize(rows), "days": rows}

    # Fog-time throughput by airline (< 200 m episodes, usable days): departures / that airline's clear median.
    by_airline = {}
    usable200 = [r for r in result.get("200", {}).get("days", [])
                 if r["status"] in ("resumed", "no_stoppage", "not_resumed")]
    for name, pfx in AIRLINE_GROUPS.items():
        a_base = baseline([[None if i in set(days[d.isoformat()]["gap_slots"]) else c
                            for i, c in enumerate(slot_counts(_load_raw(d)["flights"], d, pfx))] for d in clear_ok])
        got = want = 0.0
        for r in usable200:
            d = dt.date.fromisoformat(r["date"])
            cnt = slot_counts(_load_raw(d)["flights"], d, pfx)
            g = set(days[r["date"]]["gap_slots"])
            first = max(slot_of(d, dt.datetime.fromisoformat(r["fog_start"])), 0)
            last = slot_of(d, dt.datetime.fromisoformat(r["fog_cleared_at"]) - dt.timedelta(minutes=1))
            for i in range(first, last + 1):
                if i not in g and eligible(base, i) and a_base[i] is not None:
                    got += cnt[i]
                    want += a_base[i]
        by_airline[name] = {"prefixes": list(pfx), "fog_departures": int(got), "clear_median_sum": want,
                            "fog_throughput": round(got / want, 3) if want else None}

    labels = slot_labels()
    slots = {
        "airport": "VIDP", "slot_minutes": SLOT_MIN, "slot_start_ist": labels,
        "note": "slot i starts at 05:30 IST + 30*i min (slot 0 = 00:00 UTC); one UTC day per date",
        "prefixes": list(prefixes), "min_baseline": MIN_BASELINE,
        "clear_days": [d.isoformat() for d in clear_ok],
        "clear_days_dropped": [d.isoformat() for d in clear if d not in clear_ok],
        "clear_median": base,
        "days": days,
    }
    res = {
        "airport": "VIDP",
        "default_threshold_m": 200,
        "source": "OpenSky /flights/departure (firstSeen) + IEM VIDP METAR",
        "definitions": {
            "departures": f"callsign prefix in {list(prefixes)}; firstSeen ≈ take-off",
            "baseline": "per 30-min IST slot, median over clear days (data-gap slots ignored)",
            "data_gap_slot": f"zero departures from any operator while visibility >= {OUTAGE_VIS_M:g} m",
            "suppressed": f"slot inside fog episode with departures < {RESUME_FRAC:.0%} of baseline "
                          f"(baseline >= {MIN_BASELINE:g})",
            "departures_resumed": f"first slot with departures >= {RESUME_FRAC:.0%} of baseline after the last "
                                  "suppressed slot that starts before the fog cleared",
            "gap_min": "departures_resumed − fog_cleared_at (min); negative = resumed while still foggy",
            "backlog_min": f"first slot (from resumption, or fog clearance if no stoppage) where it and the next "
                           f"slot are >= {BACKLOG_FRAC:.0%} of baseline, minus fog_cleared_at (min)",
            "deficit_min": "departures missing during the fog episode (clear median − actual, slots 05:30+), "
                           "in minutes of normal departure capacity for those slots (airport-wide queue size)",
            "coverage": f"departures from dense-fog clearance to 16:00 >= {COVERAGE_FRAC:.0%} of baseline",
        },
        "thresholds": result,
        "fog_throughput_by_airline_200m": by_airline,
    }
    return {"slots": slots, "resumption": res}


def _fmt(x) -> str:
    if x is None:
        return "–"
    return f"{x:+.0f}" if isinstance(x, float) else str(x)


def markdown(res: dict) -> str:
    out = ["| threshold | fog days pulled | usable | stopped (< 50 %) | no stoppage | gap n | median | IQR (p25…p75) "
           "| p90 | within ±60 min of median | backlog median (p90) after fog cleared | departures during fog vs normal "
           "| deficit median (p90) |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for thr, block in res["thresholds"].items():
        s = block["summary"]
        iqr = "–" if s["gap_iqr_min"] is None else f"{s['gap_iqr_min']:.0f} ({_fmt(s['gap_p25_min'])}…{_fmt(s['gap_p75_min'])})"
        within = "–" if s["gap_within_60_of_median"] is None else f"{s['gap_within_60_of_median']}/{s['gap_n']}"
        back = "–" if s["backlog_median_min"] is None else f"{s['backlog_median_min']:.0f} ({s['backlog_p90_min']:.0f}) min"
        dfc = "–" if s["deficit_median_min"] is None else f"{s['deficit_median_min']:.0f} ({s['deficit_p90_min']:.0f}) min"
        thrp = "–" if s["fog_throughput_median"] is None else f"{100 * s['fog_throughput_median']:.0f} %"
        out.append(f"| {thr} m | {s['fog_days_pulled']} | {s['usable']} | {s['stoppage_days']} | {s['no_stoppage_days']} "
                   f"| {s['gap_n']} | {_fmt(s['gap_median_min'])} | {iqr} | {_fmt(s['gap_p90_min'])} | {within} "
                   f"| {back} | {thrp} | {dfc} |")
    return "\n".join(out)


def day_table(res: dict, thr: str = "200") -> str:
    out = ["| date | fog start | cleared | min vis | status | suppressed slots | resumed | gap min | backlog min | fog throughput |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["thresholds"][thr]["days"]:
        hm = lambda s: "–" if not s else s[11:16]  # noqa: E731
        fs = "–" if not r.get("fog_start") else (r["fog_start"][5:10] + " " + r["fog_start"][11:16]
                                                if r["fog_start"][:10] != r["date"] else r["fog_start"][11:16])
        thrp = r.get("fog_throughput")
        out.append(f"| {r['date']} | {fs} | {hm(r.get('fog_cleared_at'))} | {r.get('min_vis_m', '–')} | {r['status']} "
                   f"| {r.get('suppressed_slots', '–')} | {hm(r.get('departures_resumed'))} | {_fmt(r.get('gap_min'))} "
                   f"| {_fmt(r.get('backlog_min'))} | {'–' if thrp is None else f'{100 * thrp:.0f} %'} |")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefixes", default=",".join(PREFIXES), help="comma-separated ICAO callsign prefixes")
    ap.add_argument("--thresholds", default=",".join(map(str, THRESHOLDS)))
    args = ap.parse_args(argv)
    if not METAR.exists():
        print(f"missing {METAR}; run pipeline/metar/download.py first", file=sys.stderr)
        return 1
    out = run(tuple(p.strip().upper() for p in args.prefixes.split(",") if p.strip()),
              tuple(int(x) for x in args.thresholds.split(",")))
    OUT_SLOTS.write_text(json.dumps(out["slots"], indent=1), encoding="utf-8")
    OUT_RES.write_text(json.dumps(out["resumption"], indent=1), encoding="utf-8")
    print(f"wrote {OUT_SLOTS}\nwrote {OUT_RES}\n")
    print(f"clear days used: {len(out['slots']['clear_days'])}, dropped: {out['slots']['clear_days_dropped']}\n")
    print(markdown(out["resumption"]))
    print("\n| airline | fog-time departures | clear-day median for those slots | throughput |\n|---|---|---|---|")
    for name, a in out["resumption"]["fog_throughput_by_airline_200m"].items():
        t = "–" if a["fog_throughput"] is None else f"{100 * a['fog_throughput']:.0f} %"
        print(f"| {name} | {a['fog_departures']} | {a['clear_median_sum']:.0f} | {t} |")
    for thr in out["resumption"]["thresholds"]:
        print(f"\n### {thr} m\n")
        print(day_table(out["resumption"], thr))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
