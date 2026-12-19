# data/departures — OpenSky departures for VIDP

Source: OpenSky Network REST API `GET /api/flights/departure?airport=VIDP&begin&end` (OAuth2 client
credentials), via `pipeline/opensky/pull.py`. One query = one UTC day (05:30 IST → 05:29 IST next day).
`firstSeen` ≈ take-off time (ADS-B; not gate time). Raw responses: `raw/<date>.json` (git-ignored).

## Earliest date OpenSky returns for VIDP

**2022-12-20** — earliest UTC day with ≥ 1 VIDP departure, found by binary search over [2013-01-01, 2025-12-15] in 14 one-day queries (assumes data, once present, stays).

| probe date | HTTP | departures |
|---|---|---|
| 2025-12-15 | 200 | 581 |
| 2013-01-01 | 404 | 0 |
| 2019-06-24 | 404 | 0 |
| 2022-09-19 | 404 | 0 |
| 2024-05-02 | 200 | 639 |
| 2023-07-11 | 200 | 501 |
| 2023-02-13 | 200 | 627 |
| 2022-12-01 | 404 | 0 |
| 2023-01-07 | 200 | 600 |
| 2022-12-19 | 404 | 0 |
| 2022-12-28 | 200 | 619 |
| 2022-12-23 | 200 | 451 |
| 2022-12-21 | 200 | 615 |
| 2022-12-20 | 200 | 102 |

Probes are saved like any other day and are never re-pulled. Raw probe log: `earliest_probes.json`.

**Read this as a rolling window, not a fixed start.** The search ran on 2026-12-19. The earliest day is exactly 4 years
earlier, and that first day is partial: 102 departures, all after 12:00 IST, against about 600 on a normal day. So OpenSky
seems to serve only the last ~4 years, and the start moves forward one day per day. Days before the window return
HTTP 404 (for example 2022-12-19 and 2013-01-01). Saved raw files stay valid; days that fall out of the window cannot be
pulled again.

## Credit budget

Each one-day `/flights/departure` query cost **30 credits**. The `X-Rate-Limit-Remaining` header fell from 3,520 to 1,720
over 60 queries. That allows about 133 one-day queries per account per day. On 2026-12-19 we made **74 calls**: 14 for the
binary search and 60 for new days. About 1,720 credits were left.

## What was pulled (`plan.json`, 74 files in `raw/`)

Order (`pull.py --from-file data/model/fog_days.csv --clear-days 20 --max-days 110`):
1. **Fog mornings:** every date in `data/model/fog_days.csv` with fog (< 200 m) at 09:00, on or after 2022-12-20, most
   recent winter first. That is **43 days**: 2025-26: 9, 2024-25: 9, 2023-24: 15, 2022-23: 10. This exhausts the list.
   Older fog mornings are outside OpenSky's window.
2. **Clear baseline:** **20 days** spread across the same 4 winters (5 each, evenly spaced among candidates). A clear day
   has no fog-day row, and every real METAR from 04:00 to 15:00 IST shows ≥ 1500 m, with ≥ 18 reports. Clear Dec–Jan
   mornings are rare at Delhi, so 15 of the 20 are in February.
3. The other 11 files are binary-search probes. They are not used in the analysis.

The 110-day target was not reached: the fog list ran out at 43 + 20 = 63 days. Nothing was pulled twice.

## Derived files (`pipeline/opensky/resumption.py`)

- `slots.json`: passenger departures per 30-min IST slot (slot 0 = 05:30 IST = 00:00 UTC) for every fog and clear day,
  the clear-day median per slot, and data-gap slots (zero departures from any operator while visibility ≥ 200 m, which
  means a receiver outage).
- `resumption.json`: for each fog day at 200 / 500 / 1000 m: fog start and clearance (METAR), stoppage, departures
  resumed, gap, backlog, fog-time throughput and deficit, plus summaries. All definitions are in the file and in
  `notebooks/GO_NO_GO.md` (Test 2).

Passenger airlines (ICAO callsign prefix): IGO, AIC, AXB, SEJ, AKJ (Akasa), QPA, VTI (Vistara), IAD (AIX Connect),
GOW (Go First), LLR (Alliance Air). Change the list with `resumption.py --prefixes`.
