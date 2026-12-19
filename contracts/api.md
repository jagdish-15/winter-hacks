# contracts/api.md — `/v1` API contract (frozen after Sprint C0)

This file is a copy of SPEC.md §7. Code in `/backend/api` must match it exactly. Do not change this
file after C0 without updating SPEC.md first and getting sign-off from both devices.

## Endpoints (API Gateway HTTP API → Python Lambdas)

| Method + path | Returns |
|---|---|
| `POST /v1/verdict` | verdict response (below) |
| `GET /v1/conditions` | `{"obs_time","vis_m","age_min","stale","raw_metar"}` |
| `GET /v1/replay/{date}` | replay timeline |
| `GET /v1/proof` | benchmark + calibration + model params |
| `GET /v1/health` | `{"status","model_version","last_live_fetch","table_counts"}` |

## `POST /v1/verdict` request

```json
{"airline":"IndiGo","scheduled_dep":"2025-12-30T06:00+05:30","current_new_time":"2025-12-30T10:00+05:30",
 "now":"2025-12-30T09:00+05:30","mode":"fallback","deadline":null,"flight_duration_min":135,
 "fallback":{"type":"train","dep":"2025-12-30T11:00+05:30","arr":"2025-12-31T06:00+05:30","minutes_to_reach":45},
 "bags_checked":true}
```

`now` optional: when present, use the stored observation at that time (replay/demo), else `LIVE#VIDP`.

## `POST /v1/verdict` response

```json
{"verdict":"DECIDE_BY","decide_by":"2025-12-30T10:30+05:30","p_in_time":0.52,"target_time":"2025-12-30T11:00+05:30",
 "why":"If visibility is still under 200 m at 10:30, take the 11:00 train.","n_mornings":23,"low_confidence":false,
 "curve":[{"t":"09:15","p":0.08},{"t":"09:30","p":0.14}],
 "free_choice":{"active":true,"airline":"IndiGo","rule":"Delay over 2 hours: free rebooking or full refund","url":"https://www.goindigo.in/refund.html"},
 "conditions":{"obs_time":"2025-12-30T08:30+05:30","vis_m":150,"age_min":30,"stale":false},"model_version":"v1"}
```

## Errors

`{"error":{"code","message"}}`; `400` bad input, `503` tables missing.

All numbers above are placeholders.
