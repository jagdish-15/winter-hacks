# SPEC.md — Ruko Ya Niklo? (build spec for agents)

Condensed from the team PRD: https://claude.ai/artifact/CuFbAR6ummNG51ksG7Cs67 (humans read that; agents read this).

## 1. Product in one line
When fog grounds Delhi, every passenger is told **when**. Nobody tells them **whether to wait**.
We give a passenger already at Delhi airport (ICAO `VIDP`) one verdict — **WAIT**, **LEAVE**, or **DECIDE BY hh:mm** —
with calibrated odds from years of Delhi airport weather (METAR) and a backlog buffer measured from real departures (OpenSky),
and we show our track record on real past fog mornings.

**Demo-first rule:** judges score only the video. Every feature below has a video moment; nothing else gets built.

## 2. Features (all must appear in the video)
| ID | Feature | Acceptance |
|---|---|---|
| F1 | Check form | airline (IndiGo, Air India, Air India Express, SpiceJet, Akasa, Other), scheduled dep, current "new time", mode = deadline (arrive-by + flight duration, default 135 min) or fallback (type, dep, arr, minutes to reach), bags checked (y/n). Under 10 s, works at 375 px, no login |
| F2 | Verdict card | exactly one of WAIT / LEAVE / DECIDE BY hh:mm + one "why" line; deterministic |
| F3 | Odds strip | P(departs in time) %, small curve, "based on N similar mornings"; N < 15 → "low confidence" |
| F4 | Freshness stamp | latest VIDP obs: visibility m, obs time, minutes ago; amber if > 60 min old |
| F5 | Free-choice banner | delay since scheduled ≥ 120 min AND airline = IndiGo → "Delay over 2 hours: free rebooking or full refund" + link https://www.goindigo.in/refund.html. Other airlines → "Check your airline's delay policy". Never claim compensation |
| F6 | Replay mode | pick a replay morning, step by 30 min (slider + arrow keys); columns: airline said (reconstructed) / we said / reality; visibility line + departures bars; deep link `/replay/YYYY-MM-DD?t=HH:MM` |
| F7 | Proof page | calibration chart, benchmark table (us vs airline's latest time vs fixed "fog lifts by 11:00" rule), N mornings, method, limits, ground-truth source label |

Out of scope: login/Cognito, notifications, other airports, arrivals, Hindi/voice, chatbots, crew/aircraft modelling.

## 3. Verdict logic (`rykn_engine.compute_verdict`)
Pure function; the live API and the replay call the same function.

**Step 1 — target time T**
- Deadline mode: `T = arrive_by − flight_duration − 30 min`.
- Fallback mode: `T = fallback.arr − flight_duration`; also `tau = fallback.dep − fallback.minutes_to_reach − bag_retrieval`.
- `bag_retrieval = 45 min if bags_checked else 10 min` (assumptions; shown on proof page).

**Step 2 — p = P(flight departs by T)**
- Fog present now (vis < fog threshold): departure = fog-clearing time + backlog buffer. Fog-clearing time from the conditional
  survival curve for (month, hour band, visibility band) given fog persists at `now`.
- Fog already cleared: departure = last clearing time + backlog buffer.
- Read p off the resulting curve at T.

**Step 3 — verdict** (cut-offs `p_wait = 0.70`, `p_leave = 0.30` stored in MODEL item)
| Condition | Verdict | why (template) |
|---|---|---|
| p ≥ p_wait | WAIT | "On {n} similar mornings, flights got out by {T} {p}% of the time." |
| p ≤ p_leave and now < tau | LEAVE | "Only {p}% chance you leave by {T}. Your {fallback} is the safer bet." |
| p_leave < p < p_wait and now < tau | DECIDE_BY tau | "If visibility is still under {threshold} m at {tau}, take the {fallback}." |
| fallback mode and now ≥ tau | WAIT | "Your {fallback} is no longer reachable; best estimate {median departure}." |
| deadline mode and p ≤ p_leave | LEAVE | "Unlikely to make {deadline}. Use the free rebooking or refund now." |
| deadline mode and p_leave < p < p_wait | WAIT | "{p}% chance you make {deadline}. Check again in 30 minutes." |

**Edge cases (each needs a test):** fog never clears in data window (censored); fog clears before scheduled dep; overnight fog
into a second morning; missing observations (use last, mark stale); N < 15 (merge neighbouring bands, low_confidence = true);
scheduled dep > 12 h in the past → error `too_old`.

## 4. Data definitions
- **Fog present:** METAR visibility < `fog_threshold_m` (start from IMD dense-fog band; tuned from resumption data; stored in MODEL item).
- **Fog episode:** consecutive obs below threshold; ends at first obs ≥ threshold that holds 30 min.
- **Departures resumed:** first 30-min slot (IST) with departures ≥ 50% of the clear-day median for that slot.
  Departures = OpenSky `/flights/departure?airport=VIDP` rows with a passenger-airline callsign prefix (e.g. `IGO` IndiGo, `AIC` Air India); `firstSeen` ≈ take-off time.
- **Backlog buffer:** median (departures resumed − fog cleared) over fog days; also IQR.
- **Model:** Kaplan–Meier of remaining fog duration, by month × hour band × visibility band, given fog persists at query hour.
  Censor episodes still foggy at 18:00 IST. Min 15 mornings per cell, else merge. Curves at 15-min steps with n and CI.
- **Validation:** leave-one-winter-out (never random splits); Brier + reliability; buffer leave-one-day-out error (min);
  decision benchmark on replay mornings vs airline latest time vs fixed 11:00 rule.

## 5. Engine interface (contract between PA and NE)
```python
# package: /engine/rykn_engine  (import rykn_engine)
from typing import Protocol

class Tables(Protocol):
    def curve(self, month: int, hour_band: str, vis_band: str) -> dict: ...
        # {"t_min": [0,15,...], "survival": [...], "lo": [...], "hi": [...], "n": int}
    def model(self) -> dict: ...
        # {"fog_threshold_m", "vis_bands", "hour_bands", "buffer_median_min", "buffer_iqr_min",
        #  "p_wait", "p_leave", "bag_retrieval_min": {"checked":45,"none":10}, "version"}

def compute_verdict(req: dict, conditions: dict, tables: Tables) -> dict: ...
    # req = POST /v1/verdict body; conditions = {"obs_time", "vis_m", "fog_cleared_at"|None}
    # returns the response fields: verdict, decide_by, p_in_time, target_time, why, n_mornings,
    # low_confidence, curve, model_version   (free_choice + conditions are added by the handler)

def replay_morning(date: str, metar: list, departures: list, tables: Tables) -> dict: ...
    # returns the GET /v1/replay/{date} body
```
`rykn_engine.tables.JsonTables(path)` (PA) loads local JSON for tests; `DynamoTables(table_name)` (NE, in `/backend/api`) reads DynamoDB.

## 6. DynamoDB single table `rykn` (PK, SK strings)
| PK | SK | Attributes |
|---|---|---|
| `CURVE#VIDP#M{MM}#H{HH}#VIS_{BAND}` | `v1` | t_min[], survival[], lo[], hi[], n |
| `LIVE#VIDP` | `LATEST` | obs_time, vis_m, raw_metar, fetched_at |
| `MODEL#VIDP` | `v1` | fog_threshold_m, vis_bands, hour_bands, buffer_median_min, buffer_iqr_min, p_wait, p_leave, bag_retrieval_min, trained_winters |
| `REPLAY#{YYYY-MM-DD}` | `DAY` | full replay JSON (as in /contracts/fixtures/replay_demo.json) |
| `BENCH#VIDP` | `v1` | proof JSON (as in /contracts/fixtures/proof.json) |

## 7. API (`/v1`, API Gateway HTTP API → Python Lambdas)
| Method + path | Returns |
|---|---|
| `POST /v1/verdict` | verdict response (below) |
| `GET /v1/conditions` | `{"obs_time","vis_m","age_min","stale","raw_metar"}` |
| `GET /v1/replay/{date}` | replay timeline |
| `GET /v1/proof` | benchmark + calibration + model params |
| `GET /v1/health` | `{"status","model_version","last_live_fetch","table_counts"}` |

Request:
```json
{"airline":"IndiGo","scheduled_dep":"2025-12-30T06:00+05:30","current_new_time":"2025-12-30T10:00+05:30",
 "now":"2025-12-30T09:00+05:30","mode":"fallback","deadline":null,"flight_duration_min":135,
 "fallback":{"type":"train","dep":"2025-12-30T11:00+05:30","arr":"2025-12-31T06:00+05:30","minutes_to_reach":45},
 "bags_checked":true}
```
`now` optional: when present, use the stored observation at that time (replay/demo), else LIVE#VIDP.

Response:
```json
{"verdict":"DECIDE_BY","decide_by":"2025-12-30T10:30+05:30","p_in_time":0.52,"target_time":"2025-12-30T11:00+05:30",
 "why":"If visibility is still under 200 m at 10:30, take the 11:00 train.","n_mornings":23,"low_confidence":false,
 "curve":[{"t":"09:15","p":0.08},{"t":"09:30","p":0.14}],
 "free_choice":{"active":true,"airline":"IndiGo","rule":"Delay over 2 hours: free rebooking or full refund","url":"https://www.goindigo.in/refund.html"},
 "conditions":{"obs_time":"2025-12-30T08:30+05:30","vis_m":150,"age_min":30,"stale":false},"model_version":"v1"}
```
Errors: `{"error":{"code","message"}}`; 400 bad input, 503 tables missing. All numbers above are placeholders.

## 8. Frontend
React + Vite + Tailwind + Recharts, static, on Amplify Hosting. Routes: `/` (F1), `/verdict` (F2–F5), `/replay/:date` (F6), `/proof` (F7).
Verdict word ≥ 48 px; why line ≥ 18 px; WAIT green, LEAVE red, DECIDE BY amber; everything else neutral; AA contrast.
Footer everywhere: "Decision support, not a guarantee. Weather and backlog only; crew or aircraft issues are not modelled."

## 9. Demo-first requirements
- Presets: "Try Priya's morning" fills F1 from `/contracts/fixtures/request_priya.json`.
- Deep links: `/?preset=priya`, `/verdict?preset=priya&t=09:00`, `/replay/<date>?t=09:00`, `/proof`.
- Frozen clock via `now` / preset. Determinism everywhere.
- Offline fallback: frontend bundles `/contracts/fixtures/*.json`; on API failure use them and `console.warn`.
- Arrow keys step replay 30 min; Enter submits form.
- `?rec=1` recording view: hides dev badges, 1440×900 layout, slightly larger type.
- `/v1/health` checked before every take; one live shot shows today's real freshness stamp.

## 10. Non-functional
p95 `POST /v1/verdict` < 300 ms warm · no personal data stored, no IPs in logs · IAM user per person, OIDC deploys, API throttling ·
AA contrast, labelled inputs · `make tables` rebuilds all DynamoDB items from S3 · AWS Budgets alerts $5/$20 · no AWS Organizations.
