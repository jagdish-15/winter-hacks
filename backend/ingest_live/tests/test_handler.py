import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import boto3
import pytest
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import handler as ingest  # noqa: E402

REGION = "ap-south-1"
TABLE = "rykn"
FOG_METAR = "VIDP 191130Z 00000KT 0150 R28/1000V2000N FG VV002 18/18 Q1016 NOSIG"
CLEAR_METAR = "VIDP 191200Z 27008KT 9999 FEW020 SCT100 21/12 Q1015 NOSIG"


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self._text = text

    def read(self) -> bytes:
        return self._text.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def aws_env(monkeypatch):
    monkeypatch.setenv("AWS_REGION", REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("TABLE_NAME", TABLE)


def _create_table():
    boto3.client("dynamodb", region_name=REGION).create_table(
        TableName=TABLE,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
    )


def _live_item():
    table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE)
    return table.get_item(Key={"PK": "LIVE#VIDP", "SK": "LATEST"})["Item"]


@mock_aws
def test_handler_writes_live_item(aws_env):
    _create_table()
    with patch("urllib.request.urlopen", return_value=_FakeResponse(FOG_METAR + "\n")):
        assert ingest.handler({}, None) == {"ok": True}

    item = _live_item()
    assert item["raw_metar"] == FOG_METAR
    assert item["vis_m"] == 150
    assert item["obs_time"].endswith("T11:30:00+00:00")
    assert item["fetched_at"].startswith(str(datetime.now(timezone.utc).year))


@mock_aws
def test_handler_picks_most_recent_report(aws_env):
    _create_table()
    body = f"{FOG_METAR}\n{CLEAR_METAR}\n"
    with patch("urllib.request.urlopen", return_value=_FakeResponse(body)):
        ingest.handler({}, None)

    item = _live_item()
    assert item["raw_metar"] == CLEAR_METAR
    assert item["vis_m"] == ingest.VIS_MAX_M


def test_no_metar_returned_raises():
    with patch("urllib.request.urlopen", return_value=_FakeResponse("\n")):
        with pytest.raises(RuntimeError):
            ingest._latest_metar()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (FOG_METAR, 150),
        (CLEAR_METAR, 10000),
        ("VIDP 191130Z 00000KT CAVOK 18/18 Q1016 NOSIG", 10000),
        ("VIDP 191130Z 00000KT 0800NDV FG 18/18 Q1016", 800),
        ("VIDP 191130Z /////KT //// // 18/18 Q1016", None),
    ],
)
def test_parse_visibility_m(raw, expected):
    assert ingest._parse_visibility_m(raw) == expected


def test_parse_obs_time_falls_back_when_unparseable():
    fetched_at = datetime(2025, 12, 30, 9, 15, tzinfo=timezone.utc)
    assert ingest._parse_obs_time("VIDP NIL", fetched_at) == fetched_at.isoformat()
