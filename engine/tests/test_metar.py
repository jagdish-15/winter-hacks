import math

import pandas as pd
import pytest

from rykn_engine.metar import drop_synthetic, parse_metar_rows, parse_visibility


@pytest.mark.parametrize("metar, expected", [
    ("METAR VIDP 300300Z 00000KT 0150 R28/0400N R29/0350N FG NSC 08/07 Q1018 NOSIG=", 150),
    ("VIDP 300330Z 00000KT 0050 FG VV/// 07/07 Q1019", 50),
    ("VIDP 300330Z VRB02KT 0800NDV BR NSC 10/09 Q1018", 800),
    ("VIDP 301030Z 27005KT 240V300 3500 HZ NSC 22/10 Q1015 NOSIG", 3500),
    ("VIDP 301130Z 27005KT 9999 NSC 24/09 Q1014", 10000),
    ("VIDP 301130Z 27005KT CAVOK 24/09 Q1014 NOSIG", 10000),
    ("VIDP 301130Z 27005KT //// NSC 24/09 Q1014", None),
    ("VIDP 301130Z NIL", None),
    ("", None),
    (None, None),
    # Directional minimum visibility after prevailing group is ignored.
    ("VIDP 300400Z 00000KT 1200 0800SW BR NSC 10/09 Q1018", 1200),
    # Trend groups are ignored.
    ("VIDP 300400Z 00000KT 0100 FG NSC 08/07 Q1018 TEMPO 0050", 100),
    ("VIDP 300400Z 00000KT 1500 BR NSC 08/07 Q1018 BECMG 0800 FG", 1500),
    # Statute-mile forms.
    ("KJFK 300400Z 31008KT 10SM FEW250 M01/M13 A3030", 10000),
    ("KJFK 300400Z 31008KT 1/2SM FG OVC002 M01/M01 A3030", 805),
    ("KJFK 300400Z 31008KT 1 1/2SM BR OVC004 M01/M01 A3030", 2414),
    ("KJFK 300400Z 31008KT M1/4SM FG VV001 M01/M01 A3030", 402),
    ("KJFK 300400Z 31008KT P6SM SKC 10/01 A3030", 9656),
])
def test_parse_visibility(metar, expected):
    got = parse_visibility(metar)
    if expected is None:
        assert got is None
    else:
        assert got == pytest.approx(expected, abs=1)


def test_parse_metar_rows_converts_utc_to_ist_sorts_and_dedups():
    rows = [
        {"valid": "2025-12-30 03:30", "metar": "VIDP 300330Z 00000KT 0100 FG NSC 08/07 Q1018"},
        {"valid": "2025-12-30 03:00", "metar": "VIDP 300300Z 00000KT 0150 FG NSC 08/07 Q1018"},
        {"valid": "2025-12-30 03:30", "metar": "SPECI VIDP 300330Z 00000KT 0050 FG NSC 08/07 Q1018"},
        {"valid": "2025-12-30 04:00", "metar": "VIDP 300400Z 00000KT //// NSC 08/07 Q1018"},
    ]
    df = parse_metar_rows(rows)
    assert list(df.columns) == ["time_ist", "vis_m", "raw"]
    assert len(df) == 3
    assert str(df["time_ist"].dt.tz) == "Asia/Kolkata"
    assert df["time_ist"].iloc[0] == pd.Timestamp("2025-12-30 08:30", tz="Asia/Kolkata")
    assert df["time_ist"].is_monotonic_increasing
    assert df["vis_m"].iloc[0] == 150
    assert df["vis_m"].iloc[1] == 50  # last report for the duplicated minute wins
    assert df["raw"].iloc[1].startswith("SPECI")
    assert math.isnan(df["vis_m"].iloc[2])


def test_parse_metar_rows_empty():
    df = parse_metar_rows([])
    assert df.empty
    assert list(df.columns) == ["time_ist", "vis_m", "raw"]


def test_drop_synthetic_keeps_real_metars_only():
    rows = [
        {"valid": "2005-12-30 03:00", "metar": "VIDP 300300Z AUTO 00000KT 1/8SM 08/07 A2985 RMK T00800070 IEM_DS3505"},
        {"valid": "2005-12-30 03:30", "metar": "VIDP 300330Z 00000KT 0150 FG NSC 08/07 Q1018"},
    ]
    df = parse_metar_rows(rows)
    assert df["vis_m"].iloc[0] == 201  # 1/8 SM: coarse synthetic value
    real = drop_synthetic(df)
    assert len(real) == 1 and real["vis_m"].iloc[0] == 150


def test_parse_is_deterministic():
    rows = [{"valid": "2025-12-30 03:00", "metar": "VIDP 300300Z 00000KT 0150 FG NSC 08/07 Q1018"}]
    pd.testing.assert_frame_equal(parse_metar_rows(rows), parse_metar_rows(rows))
