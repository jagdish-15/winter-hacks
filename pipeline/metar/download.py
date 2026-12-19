"""Download VIDP (Delhi) METAR history from the Iowa Environmental Mesonet (IEM).

Source: IEM ASOS/METAR download service
    https://mesonet.agron.iastate.edu/request/download.phtml
    https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py

One request per winter (1 Nov -> 1 Mar, UTC), concatenated into a single CSV:

    data/raw/vidp_metar.csv   columns: station, valid (UTC, "YYYY-MM-DD HH:MM"), metar

Idempotent: if the output file already exists the script does nothing (use --force to re-download).

Usage (from repo root):
    python pipeline/metar/download.py
    python pipeline/metar/download.py --first-winter 2010 --force
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import sys
import time
from pathlib import Path

import requests

IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
STATION = "VIDP"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "data" / "raw" / "vidp_metar.csv"
FIELDS = ["station", "valid", "metar"]
SLEEP_BETWEEN_S = 2.0  # be polite to IEM
MAX_RETRIES = 4


def winter_params(start_year: int) -> dict:
    """Query params for the winter that starts in Nov of `start_year` (Nov 1 .. Mar 1 UTC)."""
    return {
        "station": STATION,
        "data": "metar",
        "year1": start_year, "month1": 11, "day1": 1,
        "year2": start_year + 1, "month2": 3, "day2": 1,
        "tz": "Etc/UTC",
        "format": "onlycomma",
        "latlon": "no",
        "elev": "no",
        "missing": "M",
        "trace": "T",
        "direct": "no",
        # 3 = routine METAR, 4 = SPECI
        "report_type": [3, 4],
    }


def fetch_winter(session: requests.Session, start_year: int) -> list[dict]:
    params = winter_params(start_year)
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(IEM_URL, params=params, timeout=300)
            if resp.status_code == 200:
                lines = [ln for ln in resp.text.splitlines() if ln and not ln.startswith("#")]
                if not lines:
                    return []
                reader = csv.DictReader(io.StringIO("\n".join(lines)))
                rows = []
                for r in reader:
                    metar = (r.get("metar") or "").strip()
                    valid = (r.get("valid") or "").strip()
                    if not metar or metar == "M" or not valid:
                        continue
                    rows.append({"station": r.get("station", STATION), "valid": valid, "metar": metar})
                return rows
            print(f"  winter {start_year}: HTTP {resp.status_code}, retry {attempt}", file=sys.stderr)
        except requests.RequestException as exc:
            print(f"  winter {start_year}: {exc!r}, retry {attempt}", file=sys.stderr)
        time.sleep(SLEEP_BETWEEN_S * 2 ** attempt)
    raise RuntimeError(f"IEM download failed for winter {start_year}")


def download(out: Path = DEFAULT_OUT, first_winter: int = 2000, last_winter: int | None = None,
             force: bool = False) -> Path:
    if out.exists() and not force:
        print(f"{out} exists; skipping (use --force to re-download)")
        return out
    today = dt.date.today()
    if last_winter is None:
        last_winter = today.year if today.month >= 11 else today.year - 1

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".csv.part")
    total = 0
    with requests.Session() as session, tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for year in range(first_winter, last_winter + 1):
            rows = fetch_winter(session, year)
            print(f"winter {year}-{(year + 1) % 100:02d}: {len(rows)} reports")
            writer.writerows(rows)
            total += len(rows)
            time.sleep(SLEEP_BETWEEN_S)
    tmp.replace(out)
    print(f"wrote {total} reports -> {out}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--first-winter", type=int, default=2000, help="start year of the first winter (Nov)")
    ap.add_argument("--last-winter", type=int, default=None, help="start year of the last winter (default: current)")
    ap.add_argument("--force", action="store_true", help="re-download even if the output exists")
    args = ap.parse_args(argv)
    download(args.out, args.first_winter, args.last_winter, args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
