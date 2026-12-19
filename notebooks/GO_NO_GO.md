# GO / NO-GO — Ruko Ya Niklo?

Two tests decide whether we build on this data. Either fails → stop and switch to Baraat Control Room.

## Test 1 — Does fog at 09:00 resolve in a predictable way? (Sprint A1)

**Question:** among winter mornings with fog at 09:00 IST, what share cleared by 12:00 vs lasted past 15:00?

**Data:** VIDP METARs from the IEM ASOS/METAR archive (`data/raw/vidp_metar.csv`, via `pipeline/metar/download.py`).
Only real METAR/SPECI reports are used. IEM's back-filled reports rebuilt from NOAA ISD (`IEM_DS3505`, hourly, visibility in
1/8-mile steps, so 201 m is the closest value to 200 m) are dropped: 17,194 of 128,380. Winters (Nov–Feb) count only if
≥ 75 % of 05:00–12:59 half-hours have a real METAR and the winter has ≥ 100 days of data. That leaves **17 winters**:
2007-08, 2009-10 and 2011-12 → 2025-26. The current 2026-27 winter is left out because it is still in progress.

**Definitions** (SPEC §4, `engine/rykn_engine/episodes.py`): fog = visibility < **200 m** (top of the IMD dense-fog band).
An episode ends at the first report ≥ 200 m that stays ≥ 200 m for 30 min. A gap of more than 3 h, or the end of the
data, censors the episode. "Unknown" = censored before the outcome was known.

**Reproduce:** `python notebooks/01_fog.py` → `data/model/fog_days.csv`, `data/model/test1.json`.

| winter | fog mornings (04–12 h) | fog at 09:00 | cleared by 12:00 | cleared 12–15 | past 15:00 | unknown | % cleared by 12:00 | % past 15:00 |
|---|---|---|---|---|---|---|---|---|
| 2007-08 | 4 | 4 | 4 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2009-10 | 21 | 15 | 15 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2011-12 | 19 | 11 | 10 | 1 | 0 | 0 | 90.9 | 0.0 |
| 2012-13 | 23 | 13 | 13 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2013-14 | 26 | 11 | 9 | 0 | 0 | 2 | 100.0 | 0.0 |
| 2014-15 | 29 | 16 | 11 | 3 | 0 | 2 | 78.6 | 0.0 |
| 2015-16 | 25 | 12 | 12 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2016-17 | 34 | 16 | 16 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2017-18 | 18 | 9 | 9 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2018-19 | 12 | 8 | 8 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2019-20 | 16 | 9 | 9 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2020-21 | 20 | 8 | 8 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2021-22 | 9 | 7 | 7 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2022-23 | 17 | 10 | 10 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2023-24 | 26 | 15 | 15 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2024-25 | 18 | 9 | 9 | 0 | 0 | 0 | 100.0 | 0.0 |
| 2025-26 | 16 | 9 | 9 | 0 | 0 | 0 | 100.0 | 0.0 |
| **ALL** | **333** | **182** | **174** | **4** | **0** | **4** | **97.8** | **0.0** |

Percentages leave out the "unknown" mornings. Mornings with fog at 09:00 cleared at: p10 09:30 · p25 10:00 · **median 10:00** ·
p75 10:30 · p90 11:30 (METARs come every 30 min, so times fall on :00 or :30).

**Threshold sensitivity** (same winters; fog at 09:00 → outcome):

| threshold | fog mornings | fog at 09:00 | % cleared by 12:00 | % past 15:00 | clearing time median (p90) |
|---|---|---|---|---|---|
| 100 m | 244 | 107 | 99.0 | 0.0 | 10:00 (11:00) |
| **200 m** | **333** | **182** | **97.8** | **0.0** | **10:00 (11:30)** |
| 500 m | 669 | 360 | 90.7 | 0.3 | 10:30 (12:00) |
| 1000 m | 1391 | 1047 | 74.8 | 7.2 | 11:00 (13:54) |

**Verdict (Test 1):** The weather signal is strong and steady across 17 winters. Dense fog that is still there at 09:00
lifted by noon on 98 % of mornings, and never lasted past 15:00. So the METAR model will give confident, well-calibrated
odds rather than coin-flips. Most of the WAIT-vs-LEAVE uncertainty must come from the departure backlog (Test 2). The
threshold tuning (500–1000 m, where 7 % last past 15:00) is still open. → **Test 1: PASS** (team confirms when Test 2 is in).

## Test 2 — Do departures resume a predictable time after fog clears? (Sprint A2)

_TODO in A2: for fog days with departures, (resumed − fog cleared) in minutes: median, IQR, days within ±60 min of median._
