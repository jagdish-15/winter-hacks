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

**Question:** on fog mornings, how long after fog clears do departures resume, and how steady is that gap? Test 1 showed
dense fog at 09:00 nearly always lifts by noon (median 10:00, p90 11:30). So the product adds value over "fog lifts by
~11:30" only if the backlog gap that follows is long and variable.

**Data:** OpenSky `/flights/departure?airport=VIDP`, one UTC day per query (`pipeline/opensky/pull.py`, details in
`data/departures/README.md`). OpenSky serves VIDP only from **2022-12-20**, a rolling ~4-year window, so only 4 winters
are covered (2022-23 → 2025-26). Pulled: all **43** fog-at-09:00 mornings from `fog_days.csv` in that window, plus **20**
clear winter days as the baseline. Departures = passenger-airline callsigns (IGO, AIC, AXB, SEJ, AKJ, VTI, IAD, GOW, LLR);
`firstSeen` ≈ take-off. Fog start and clearance at each threshold come from the METARs (same episode rules as Test 1).

**Definitions** (`pipeline/opensky/resumption.py`; 30-min IST slots; baseline = clear-day median per slot):
- **Stoppage:** ≥ 2 consecutive slots (1 h) below 50 % of baseline, starting inside the fog episode. A single low
  half-hour is noise: it happens on 5 of 20 clear days, while a 1-hour run happens on none.
- **Departures resumed** (SPEC §4): the first slot ≥ 50 % of baseline after the last stoppage.
  **Gap = resumed − fog cleared.** A negative gap means departures restarted while it was still foggy.
- **Backlog cleared:** the first slot, counted from resumption or from fog clearance on no-stoppage days, where that slot
  and the next are both ≥ 90 % of baseline. Reported in minutes after fog cleared.
- **Fog throughput:** departures during the fog ÷ baseline for those slots. **Deficit:** the departures missing during
  fog, expressed as minutes of normal capacity (the size of the airport-wide queue).
- **Data quality:** a slot with zero departures from *any* operator while visibility is ≥ 200 m is treated as a receiver
  outage and masked. A day is excluded if departures from clearance to 16:00 are < 50 % of baseline: this drops
  2022-12-20 (the first, partial OpenSky day) and 2023-12-02 (the feed died at 11:00).

**Reproduce:** `python pipeline/opensky/resumption.py` → `data/departures/slots.json`, `data/departures/resumption.json`.

| threshold | fog mornings usable | ≥ 1 h stoppage | no stoppage | gap median | gap IQR (p25 … p75) | gap p90 | within ±60 min of median | backlog cleared after fog: median (p90) | departures during fog vs normal: median (p10) | deficit: median (p90) |
|---|---|---|---|---|---|---|---|---|---|---|
| **200 m** | **41** | **6** | **35** | **−105 min** | **98 (−165 … −68)** | **−15** | **3 / 6** | **30 (150) min** | **86 % (66 %)** | **34 (97) min** |
| 500 m | 40 | 6 | 34 | −180 min | 83 (−233 … −150) | −90 | 4 / 6 | 0 (120) min | 87 % (72 %) | 45 (106) min |
| 1000 m | 34 | 6 | 28 | −270 min | 218 (−300 … −83) | +15 | 3 / 6 | 0 (162) min | 88 % (71 %) | 47 (120) min |

Usable counts are lower at 500 m and 1000 m because more episodes are censored (still foggy at 18:00 or across a data
gap): 1 at 500 m and 7 at 1000 m. One fog-day probe (2013-01-01) is outside OpenSky's window. Gaps fall on 30-min steps
because METARs come every 30 min.

The 6 mornings with a real stoppage (200 m):

| date | fog cleared | departures resumed | gap | stopped for | fog throughput |
|---|---|---|---|---|---|
| 2023-01-09 | 11:00 | 09:00 | −120 | 1 h | 82 % |
| 2023-12-25 | 10:00 | 07:00 | −180 | 1 h | 64 % |
| 2023-12-27 | 11:30 | 08:30 | −180 | 1 h | 82 % |
| 2024-01-14 | 11:30 | 10:00 | −90 | 4.5 h (from 05:30) | 32 % |
| 2024-11-13 | 10:00 | 10:30 | +30 | 1 h | 86 % |
| 2025-12-15 | 10:30 | 09:30 | −60 | 4 h (from 05:30) | 16 % |

Fog-time throughput by airline (200 m, 41 mornings): IndiGo **80 %**, Air India + Vistara 90 %, SpiceJet 94 %,
Air India Express 98 %, Akasa 104 %.

**Limits:** OpenSky only counts take-offs. Cancelled flights lower demand, which makes throughput look better than
passengers felt it. Counts say nothing about any one flight's delay. The data covers only 4 winters. 15 of the 20 clear
baseline days are in February, because clear Dec–Jan mornings are rare.

**Verdict (Test 2):** No. The backlog gap is neither long nor variable enough. Departures at Delhi do not wait for the
fog to lift. On 35 of 41 fog mornings (85 %), passenger departures never fell below half of normal for even an hour. A
typical fog morning ran at 86 % of clear-day throughput, so the airport-wide queue was about 34 min of capacity (p90
97 min). On the 6 mornings where departures did stop, they restarted a median **105 min before** visibility reached
200 m (IQR 98 min). Only one of the six restarted after clearance. At 500 m and 1000 m the restart came even earlier.
So SPEC §3's model (departure = fog clearing + backlog buffer) would be wrong in a fixed direction: it predicts take-offs
too late. Airport-level odds built from it add nothing over "fog lifts by ~11:30", and both misread the situation in the
same way. The real variation is *which* flights wait: IndiGo ran at 80 % in fog, Air India Express at 98 %, which points
to airline and crew CAT III readiness. Airport-wide METAR + OpenSky counts cannot map that to a passenger's own flight.
→ **Test 2: FAIL as specified.** By the go/no-go rule (either test fails → stop), this points to **no-go** unless the
team reframes the model, for example per-airline throughput in fog instead of fog clearing + buffer. The team decides.
