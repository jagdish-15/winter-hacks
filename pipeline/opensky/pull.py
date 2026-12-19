"""Pull VIDP (Delhi) departures from the OpenSky Network REST API, one day per call.

API: GET https://opensky-network.org/api/flights/departure?airport=VIDP&begin=<unix>&end=<unix>
     (historical flights, batch-processed nightly; 404 = no flights in the interval)
Auth: OAuth2 client-credentials token from
     https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token
     Credentials: OPENSKY_CLIENT_ID / OPENSKY_CLIENT_SECRET from the environment or the git-ignored .env.
     (.env may also be OpenSky's downloaded credentials.json shape: {"clientId": ..., "clientSecret": ...}.)
     Credential values are never printed.

One "day" = one UTC day, 00:00-23:59:59 UTC = 05:30 IST that day -> 05:29 IST the next day. One UTC day is one
OpenSky partition (cheapest query) and covers the whole fog morning (fog clears ~09:00-12:00 IST).

Output: data/departures/raw/<YYYY-MM-DD>.json  {"date", "begin", "end", "status", "fetched_at", "flights": [...]}
Saved dates are never re-pulled. Sleeps 2 s between calls; on HTTP 429 waits X-Rate-Limit-Retry-After-Seconds.

Usage (from repo root):
    python pipeline/opensky/pull.py --find-earliest                       # binary search, writes README
    python pipeline/opensky/pull.py --from-file data/model/fog_days.csv --clear-days 20 --max-days 110
    python pipeline/opensky/pull.py --dates 2024-12-30 2025-01-04
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[2]
RAW_DIR = REPO / "data" / "departures" / "raw"
README = REPO / "data" / "departures" / "README.md"
PROBES = REPO / "data" / "departures" / "earliest_probes.json"
API = "https://opensky-network.org/api/flights/departure"
TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
AIRPORT = "VIDP"
SLEEP_S = 2.0
MAX_429_WAITS = 3


# ---------------------------------------------------------------- credentials / token
def _credentials() -> tuple[str, str]:
    cid, secret = os.environ.get("OPENSKY_CLIENT_ID"), os.environ.get("OPENSKY_CLIENT_SECRET")
    env = REPO / ".env"
    if (not cid or not secret) and env.exists():
        text = env.read_text(encoding="utf-8").strip()
        if text.startswith("{"):
            data = json.loads(text)
            cid = cid or data.get("clientId") or data.get("OPENSKY_CLIENT_ID")
            secret = secret or data.get("clientSecret") or data.get("OPENSKY_CLIENT_SECRET")
        else:
            from dotenv import dotenv_values
            vals = dotenv_values(env)
            cid = cid or vals.get("OPENSKY_CLIENT_ID")
            secret = secret or vals.get("OPENSKY_CLIENT_SECRET")
    if not cid or not secret:
        raise SystemExit("OpenSky credentials missing: set OPENSKY_CLIENT_ID and OPENSKY_CLIENT_SECRET in .env")
    return cid, secret


class OpenSky:
    def __init__(self, session: requests.Session | None = None):
        self.s = session or requests.Session()
        self._token: str | None = None
        self._token_exp = 0.0
        self.calls = 0
        self.last_remaining: str | None = None

    def token(self) -> str:
        if self._token is None or time.time() > self._token_exp - 60:
            cid, secret = _credentials()
            r = self.s.post(TOKEN_URL, data={"grant_type": "client_credentials", "client_id": cid,
                                             "client_secret": secret}, timeout=30)
            if r.status_code != 200:
                raise SystemExit(f"OpenSky token request failed: HTTP {r.status_code}")
            body = r.json()
            self._token = body["access_token"]
            self._token_exp = time.time() + float(body.get("expires_in", 1800))
        return self._token

    def departures(self, begin: int, end: int) -> tuple[int, list[dict]]:
        """(status, flights). status 200 with flights, 404 = none in interval."""
        for _ in range(MAX_429_WAITS + 1):
            r = self.s.get(API, params={"airport": AIRPORT, "begin": begin, "end": end},
                           headers={"Authorization": f"Bearer {self.token()}"}, timeout=120)
            self.calls += 1
            self.last_remaining = r.headers.get("X-Rate-Limit-Remaining", self.last_remaining)
            if r.status_code == 429:
                wait = int(float(r.headers.get("X-Rate-Limit-Retry-After-Seconds", "60")))
                print(f"  429 rate-limited; credits exhausted? retry after {wait} s", file=sys.stderr)
                if wait > 900:
                    raise SystemExit(f"OpenSky credits exhausted; retry after {wait} s (~{wait / 3600:.1f} h)")
                time.sleep(wait + 1)
                continue
            if r.status_code == 401:
                self._token = None
                continue
            if r.status_code == 404:
                return 404, []
            if r.status_code != 200:
                raise RuntimeError(f"OpenSky HTTP {r.status_code}: {r.text[:200]}")
            return 200, r.json()
        raise SystemExit("OpenSky: still rate-limited after retries")


# ---------------------------------------------------------------- one day
def day_window(date: dt.date) -> tuple[int, int]:
    begin = int(dt.datetime(date.year, date.month, date.day, tzinfo=dt.timezone.utc).timestamp())
    return begin, begin + 86400 - 1


def raw_path(date: dt.date) -> Path:
    return RAW_DIR / f"{date.isoformat()}.json"


def is_saved(date: dt.date) -> bool:
    return raw_path(date).exists()


def load_saved(date: dt.date) -> dict:
    return json.loads(raw_path(date).read_text(encoding="utf-8"))


def pull(date: dt.date, client: OpenSky) -> dict:
    """Fetch one UTC day of VIDP departures and save it; returns the saved record. Never re-pulls."""
    if is_saved(date):
        return load_saved(date)
    begin, end = day_window(date)
    status, flights = client.departures(begin, end)
    rec = {"date": date.isoformat(), "airport": AIRPORT, "begin": begin, "end": end, "status": status,
           "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "flights": flights}
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw_path(date).write_text(json.dumps(rec), encoding="utf-8")
    time.sleep(SLEEP_S)
    return rec


# ---------------------------------------------------------------- earliest date (binary search)
def find_earliest(client: OpenSky, lo: dt.date, hi: dt.date, min_flights: int = 1) -> tuple[dt.date, list[dict]]:
    """Earliest date in [lo, hi] for which OpenSky returns >= min_flights VIDP departures.

    Assumes availability is monotone (no data before some date, data after). `hi` must have data.
    Each probe is a normal one-day pull, so it is saved and never repeated.
    """
    probes: list[dict] = []

    def has_data(d: dt.date) -> bool:
        rec = pull(d, client)
        n = len(rec["flights"])
        probes.append({"date": d.isoformat(), "status": rec["status"], "flights": n})
        print(f"  probe {d}: HTTP {rec['status']}, {n} departures")
        return n >= min_flights

    if not has_data(hi):
        raise SystemExit(f"no data at upper bound {hi}")
    if has_data(lo):
        return lo, probes
    a, b = lo, hi  # invariant: a has no data, b has data
    while (b - a).days > 1:
        mid = a + (b - a) // 2
        if has_data(mid):
            b = mid
        else:
            a = mid
    return b, probes


# ---------------------------------------------------------------- choosing dates to pull
def _winter_of(d: dt.date) -> str | None:
    if d.month >= 11:
        return f"{d.year}-{(d.year + 1) % 100:02d}"
    if d.month <= 2:
        return f"{d.year - 1}-{d.year % 100:02d}"
    return None


def fog_dates(fog_days_csv: Path, earliest: dt.date) -> list[dt.date]:
    """Fog-at-09:00 mornings on/after `earliest`, most recent winter first (dates ascending inside a winter)."""
    import pandas as pd
    df = pd.read_csv(fog_days_csv, dtype={"date": str})
    df = df[df["fog_at_check"].astype(str) == "True"]
    dates = [dt.date.fromisoformat(s) for s in df["date"]]
    dates = [d for d in dates if d >= earliest]
    return sorted(dates, key=lambda d: (-int(_winter_of(d)[:4]), d))


def clear_dates(metar_csv: Path, winters: list[str], n: int, earliest: dt.date,
                exclude: set[dt.date], min_vis_m: float = 1500.0) -> list[dt.date]:
    """`n` clear winter days spread evenly across `winters` (deterministic).

    Clear = every real METAR 04:00-15:00 IST has visibility >= min_vis_m, with >= 18 reports in that window
    (good coverage), and the day is not a fog day. Within each winter, picks evenly spaced candidates.
    """
    sys.path.insert(0, str(REPO / "engine"))
    from rykn_engine.metar import load_metar
    obs = load_metar(metar_csv, native_only=True).dropna(subset=["vis_m"])
    obs = obs[(obs["time_ist"].dt.hour >= 4) & (obs["time_ist"].dt.hour < 15)]
    obs = obs.assign(date=obs["time_ist"].dt.date)
    g = obs.groupby("date")["vis_m"].agg(["min", "size"])
    cands = sorted(d for d, row in g.iterrows()
                   if row["min"] >= min_vis_m and row["size"] >= 18 and d >= earliest
                   and d not in exclude and _winter_of(d) in winters)
    by_winter: dict[str, list[dt.date]] = {w: [d for d in cands if _winter_of(d) == w] for w in winters}
    winters = [w for w in winters if by_winter[w]]
    quota = {w: n // len(winters) for w in winters}
    for w in winters[: n - sum(quota.values())]:  # remainder to the most recent winters
        quota[w] += 1
    out: list[dt.date] = []
    for w in winters:
        c, k = by_winter[w], min(quota[w], len(by_winter[w]))
        out += [c[int((i + 0.5) * len(c) / k)] for i in range(k)]
    return out


def write_readme(earliest: dt.date, probes: list[dict], lo: dt.date, hi: dt.date) -> None:
    lines = [
        "# data/departures — OpenSky departures for VIDP",
        "",
        "Source: OpenSky Network REST API `GET /api/flights/departure?airport=VIDP&begin&end` (OAuth2 client",
        "credentials), via `pipeline/opensky/pull.py`. One query = one UTC day (05:30 IST → 05:29 IST next day).",
        "`firstSeen` ≈ take-off time (ADS-B; not gate time). Raw responses: `raw/<date>.json` (git-ignored).",
        "",
        "## Earliest date OpenSky returns for VIDP",
        "",
        f"**{earliest.isoformat()}** — earliest UTC day with ≥ 1 VIDP departure, found by binary search over "
        f"[{lo.isoformat()}, {hi.isoformat()}] in {len(probes)} one-day queries (assumes data, once present, stays).",
        "",
        "| probe date | HTTP | departures |",
        "|---|---|---|",
    ]
    lines += [f"| {p['date']} | {p['status']} | {p['flights']} |" for p in probes]
    lines += ["", "Probes are saved like any other day and are never re-pulled. Raw probe log: `earliest_probes.json`.", ""]
    README.parent.mkdir(parents=True, exist_ok=True)
    README.write_text("\n".join(lines), encoding="utf-8")
    PROBES.write_text(json.dumps({"earliest": earliest.isoformat(), "lo": lo.isoformat(), "hi": hi.isoformat(),
                                  "probes": probes}, indent=2), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--find-earliest", action="store_true")
    ap.add_argument("--lo", default="2013-01-01")
    ap.add_argument("--hi", default="2025-12-15")
    ap.add_argument("--from-file", type=Path, help="fog_days.csv; pulls fog-at-09:00 mornings")
    ap.add_argument("--clear-days", type=int, default=0)
    ap.add_argument("--max-days", type=int, default=110, help="stop when this many planned days are saved")
    ap.add_argument("--metar", type=Path, default=REPO / "data" / "raw" / "vidp_metar.csv")
    ap.add_argument("--dates", nargs="*", default=[])
    ap.add_argument("--plan-only", action="store_true", help="print the plan, make no API calls")
    args = ap.parse_args(argv)

    client = OpenSky()
    if args.find_earliest:
        lo, hi = dt.date.fromisoformat(args.lo), dt.date.fromisoformat(args.hi)
        earliest, probes = find_earliest(client, lo, hi)
        write_readme(earliest, probes, lo, hi)
        print(f"earliest VIDP date: {earliest} ({client.calls} API calls; credits left: {client.last_remaining})")
        return 0

    plan: list[tuple[str, dt.date]] = [("date", dt.date.fromisoformat(s)) for s in args.dates]
    if args.from_file:
        earliest = dt.date.fromisoformat(json.loads(PROBES.read_text(encoding="utf-8"))["earliest"])
        fog = fog_dates(args.from_file, earliest)[: max(args.max_days - args.clear_days, 0)]
        plan += [("fog", d) for d in fog]
        if args.clear_days:
            winters = sorted({_winter_of(d) for d in fog}, reverse=True)
            src = args.metar if args.metar.exists() else args.metar.with_suffix(".csv.part")
            clear = clear_dates(src, winters, args.clear_days, earliest, set(fog))
            plan += [("clear", d) for d in clear]
    plan = plan[: args.max_days] if args.from_file else plan
    saved = sum(is_saved(d) for _, d in plan)
    print(f"plan: {len(plan)} days ({sum(k == 'fog' for k, _ in plan)} fog, "
          f"{sum(k == 'clear' for k, _ in plan)} clear); {saved} already saved")
    (REPO / "data" / "departures" / "plan.json").write_text(
        json.dumps([{"kind": k, "date": d.isoformat()} for k, d in plan], indent=2), encoding="utf-8")
    if args.plan_only:
        for k, d in plan:
            print(f"  {k:5s} {d}{'  (saved)' if is_saved(d) else ''}")
        return 0
    for k, d in plan:
        if is_saved(d):
            continue
        rec = pull(d, client)
        print(f"  {k:5s} {d}: HTTP {rec['status']}, {len(rec['flights'])} departures "
              f"(calls {client.calls}, credits left {client.last_remaining})")
    print(f"done: {sum(is_saved(d) for _, d in plan)}/{len(plan)} planned days saved; {client.calls} API calls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
