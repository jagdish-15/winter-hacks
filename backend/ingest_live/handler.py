"""Live VIDP METAR ingest.

Source: NOAA Aviation Weather Center data API — free, no API key, no registration:
  https://aviationweather.gov/api/data/metar?ids=VIDP&format=raw&hours=2
No published rate limit, fair use only. template.yaml polls every 15 min (~96
calls/day), well inside fair use. VIDP reports at :00 and :30 plus SPECI reports
when visibility swings, so a 15-min poll never misses a report.

Writes LIVE#VIDP / LATEST per SPEC.md §6. Standard library only: no requests, no
layer, nothing for `sam build` to install.
"""

import os
import re
import urllib.request
from datetime import datetime, timezone

import boto3

METAR_URL = "https://aviationweather.gov/api/data/metar?ids=VIDP&format=raw&hours=2"
VIS_MAX_M = 10000

_OBS_TIME = re.compile(r"\b(\d{2})(\d{2})(\d{2})Z\b")
_VIS_TOKEN = re.compile(r"^(\d{4})(NDV|[NSEW]{1,2})?$")


def _obs_sort_key(raw: str) -> tuple[int, int, int]:
    match = _OBS_TIME.search(raw)
    if not match:
        return (0, 0, 0)
    day, hour, minute = (int(g) for g in match.groups())
    return (day, hour, minute)


def _latest_metar() -> str:
    with urllib.request.urlopen(METAR_URL, timeout=10) as response:
        text = response.read().decode("utf-8")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("no METAR returned for VIDP")
    return max(lines, key=_obs_sort_key)


def _parse_visibility_m(raw: str) -> int | None:
    if "CAVOK" in raw:
        return VIS_MAX_M
    for token in raw.split():
        match = _VIS_TOKEN.match(token)
        if match:
            vis = int(match.group(1))
            # 9999 is the ICAO code for "10 km or more", not a 9999 m reading.
            return VIS_MAX_M if vis >= 9999 else vis
    return None


def _parse_obs_time(raw: str, fetched_at: datetime) -> str:
    match = _OBS_TIME.search(raw)
    if not match:
        return fetched_at.isoformat()
    day, hour, minute = (int(g) for g in match.groups())
    try:
        obs = fetched_at.replace(
            day=day, hour=hour, minute=minute, second=0, microsecond=0
        )
    except ValueError:
        # Report stamped with a day that does not exist in this month: it rolled
        # over from the previous month right after UTC midnight.
        return fetched_at.isoformat()
    return obs.isoformat()


def _table():
    region = os.environ.get("AWS_REGION", "ap-south-1")
    name = os.environ.get("TABLE_NAME", "rykn")
    return boto3.resource("dynamodb", region_name=region).Table(name)


def handler(event, context):
    fetched_at = datetime.now(timezone.utc)
    raw = _latest_metar()
    _table().put_item(
        Item={
            "PK": "LIVE#VIDP",
            "SK": "LATEST",
            "obs_time": _parse_obs_time(raw, fetched_at),
            "vis_m": _parse_visibility_m(raw),
            "raw_metar": raw,
            "fetched_at": fetched_at.isoformat(),
        }
    )
    return {"ok": True}
