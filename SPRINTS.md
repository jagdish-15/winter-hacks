# SPRINTS.md — two-device build plan

**Device A — Data, engine and API logic** (Python). **Device B — Cloud and app** (AWS, CI, frontend).
After Sprint C0 the two devices never edit the same file, and no sprint waits for the other device's code:
they meet only through the frozen contract, stub handlers and the engine interface created in C0.

Agents never run git. After every sprint a human commits, pushes and opens a PR (routine at the bottom).

## Status (humans tick after each merge)
| Sprint | Device | Goal | Target (IST) | Done |
|---|---|---|---|---|
| C0 | one device | Contract, stubs, skeleton | Sat 13:00–13:30 | ☐ |
| A1 | A | METAR → fog episodes → go/no-go test 1 | Sat 13:30–14:30 | ☐ |
| A2 | A | OpenSky → departures resumed → go/no-go test 2 | Sat 14:30–15:30 | ☐ |
| A3 | A | Engine: survival, buffer, compute_verdict + tests | Sat 15:30–17:30 | ☐ |
| A4 | A | Tables, replay, proof JSON | Sat 17:30–19:00 | ☐ |
| A5 | A | Real API handlers + DynamoDB loader | Sat 19:00–21:00 | ☐ |
| A6 | A | Numbers + writeup draft | Sun 08:00–10:00 | ☐ |
| B1 | B | SAM template + Makefile | Sat 13:30–14:30 | ☐ |
| B2 | B | CI/CD workflows + live METAR ingest | Sat 14:30–15:30 | ☐ |
| B3 | B | Frontend scaffold, API client, F1 form | Sat 15:30–17:00 | ☐ |
| B4 | B | Verdict screen F2–F5 | Sat 17:00–19:00 | ☐ |
| B5 | B | Replay F6 + proof F7 | Sat 19:00–21:00 | ☐ |
| B6 | B | Recording view, Amplify, README, p95 | Sat 21:00–23:00 | ☐ |
| FREEZE | both | Bug fixes only after this | Sat 23:00 | ☐ |

Go/no-go: when A2 finishes, the team decides (both tests in `notebooks/GO_NO_GO.md`). Either fails → stop and switch to Baraat Control Room.

---

## C0 · Contract, stubs, skeleton (run on ONE device, merge before anything else)
1. Folder skeleton with `.gitkeep`: `engine/rykn_engine/`, `engine/tests/`, `notebooks/`, `pipeline/{metar,opensky,build_tables}/`, `backend/api/`, `backend/ingest_live/`, `infra/`, `frontend/`, `video/`, `scripts/`, `contracts/fixtures/`, `data/{raw,labels,departures,model,replay}/`, `docs/`.
2. `.gitignore`: Python, Node, `.env*`, `.aws-sam/`, `node_modules/`, `dist/`, `data/raw/**` and `data/departures/raw/**` (large raw data stays local/S3), `.ipynb_checkpoints/`.
3. `contracts/api.md`: the five endpoints exactly as SPEC.md §7.
4. `contracts/fixtures/`: `request_priya.json`, `verdict_priya.json`, `verdict_wait.json`, `verdict_leave.json`, `verdict_lowconf_stale.json`, `conditions.json`, `replay_demo.json` (06:00–15:00 every 30 min, 19 steps, plausible placeholder values incl. vis_m and departures per slot), `proof.json`, `health.json`. Every fixture has top-level `"_placeholder": true`. Field names exactly as SPEC.md.
5. Engine skeleton: `engine/pyproject.toml` (package `rykn_engine`, Python 3.12, **no runtime dependencies**; optional extra `offline` = pandas, numpy, lifelines), `engine/requirements.txt` (empty: this is what the Lambda layer installs), `engine/requirements-offline.txt` (pandas, numpy, lifelines, requests, python-dotenv), `engine/rykn_engine/__init__.py` exporting `compute_verdict`, `replay_morning`, `Tables` with **stub bodies** that raise `NotImplementedError`, `engine/rykn_engine/tables.py` with the `Tables` Protocol and an empty `JsonTables` class.
6. Stub handlers in `backend/api/`: `verdict.py`, `conditions.py`, `replay.py`, `proof.py`, `health.py`, each with `def handler(event, context)` returning the matching fixture (read from a copy bundled at `backend/api/fixtures/`), status 200, JSON, CORS header `Access-Control-Allow-Origin: *`. Plus `backend/api/requirements.txt` (boto3 not needed: in runtime) and `backend/ingest_live/handler.py` stub returning `{"ok": true}`.
7. `docs/numbers.md` and `docs/writeup.md` with headings only.
- **Done when:** all JSON parses; `python -c "import sys; sys.path.insert(0,'engine'); import rykn_engine"` works; each stub handler returns its fixture when called locally.

---

## Device A sprints

### A1 · METAR → fog episodes → go/no-go test 1
- `pipeline/metar/download.py`: download VIDP METAR from the Iowa Environmental Mesonet ASOS download service (all available winters, Nov–Feb) → `data/raw/vidp_metar.csv`. Idempotent; skips if file exists.
- `engine/rykn_engine/metar.py`: parse to a DataFrame: `time_ist`, `vis_m` (handle CAVOK, `////`, statute-mile forms if any), `raw`.
- `engine/rykn_engine/episodes.py`: fog episodes per SPEC §4; threshold argument (default from IMD dense-fog band).
- `notebooks/01_fog.ipynb` (or `.py`): list fog mornings → `data/model/fog_days.csv`; Test 1: among mornings with fog at 09:00, share cleared by 12:00 vs lasting past 15:00, per winter and overall.
- `notebooks/GO_NO_GO.md`: Test 1 numbers + one-sentence verdict.
- Tests: `engine/tests/test_metar.py`, `test_episodes.py` (synthetic METAR rows).
- **Done when:** `pytest engine` green; `fog_days.csv` exists; GO_NO_GO.md has Test 1.

### A2 · OpenSky → departures resumed → go/no-go test 2
- `pipeline/opensky/pull.py`: OAuth2 client-credentials token from `.env` (`OPENSKY_CLIENT_ID`, `OPENSKY_CLIENT_SECRET`); `pull(date)` → `data/departures/raw/<date>.json`; skip saved dates; sleep 2 s between calls; on 429 wait `X-Rate-Limit-Retry-After-Seconds`. CLI: `--from-file data/model/fog_days.csv --clear-days 20`.
- `pipeline/opensky/resumption.py`: keep passenger-airline callsign prefixes (configurable list, e.g. IGO, AIC, AXB, SEJ, QPA); 30-min IST slot counts; clear-day median per slot; `departures_resumed` per SPEC §4 → `data/departures/resumption.json` and `data/departures/slots.json`.
- Record the earliest date OpenSky returns in `data/departures/README.md`.
- Test 2 in GO_NO_GO.md: for fog days with departures, (resumed − fog cleared) in minutes: median, IQR, and how many days within ±60 min of the median.
- **Done when:** resumption.json covers all pulled fog days; GO_NO_GO.md has Test 2.

### A3 · Engine core
- `survival.py`: Kaplan–Meier (lifelines) of remaining fog duration conditioned on fog at query time; by month × hour band × visibility band; censor at 18:00 IST; merge cells with n < 15; curves at 15-min steps with lo/hi.
- `buffer.py`: median + IQR from `resumption.json`.
- `verdict.py`: `compute_verdict` exactly per SPEC §3 (all rows of the table, all templates).
- `tables.py`: `JsonTables(path)` loading CURVE + MODEL items from `data/model/tables.json`.
- **Runtime split:** `verdict.py`, `tables.py`, `replay.py` and `__init__.py` use the standard library only (they run in Lambda). pandas/numpy/lifelines are imported only inside `metar.py`, `episodes.py`, `survival.py`, `buffer.py` and `/pipeline`, which run offline.
- Tests: every SPEC §3 edge case + determinism + `request_priya.json` gives a response matching `contracts/fixtures/verdict_priya.json` field names and types.
- **Done when:** `pytest engine` green.

### A4 · Tables, replay, proof
- `pipeline/build_tables/build.py` → `data/model/tables.json` (CURVE#… and MODEL#VIDP items in DynamoDB item shape).
- `engine/rykn_engine/replay.py`: `replay_morning` per SPEC §5, using only information available at each step; "airline said" = reconstructed as last estimate pushed in 60-min steps (label it reconstructed).
- `pipeline/build_tables/replay.py` → `data/replay/<date>.json` for every fog morning with departures; print the 3 clearest demo stories (big gap between airline's pushes and reality).
- `pipeline/build_tables/proof.py`: leave-one-winter-out calibration (Brier, 10 reliability bins), buffer leave-one-day-out error, decision benchmark (ours vs airline latest time vs fixed 11:00 rule) → `data/proof.json` shaped like `contracts/fixtures/proof.json`.
- **Done when:** files exist; proof.json has real numbers; demo dates printed in the Sprint report.

### A5 · Real API handlers + loader
- `pipeline/build_tables/load.py`: batch-write tables.json, replay/*.json (as `REPLAY#<date>`/`DAY`), proof.json (`BENCH#VIDP`/`v1`) to DynamoDB table from env `TABLE_NAME` (default `rykn`), region ap-south-1.
- `backend/api/tables_dynamo.py`: `DynamoTables` implementing `Tables`.
- Replace stub internals (keep file names and `handler` signatures): `verdict.py` (validate → 400s; conditions from stored obs at `now` or `LIVE#VIDP`; `compute_verdict`; add `free_choice` via `policy.py` per SPEC F5; add `conditions`), `conditions.py`, `replay.py`, `proof.py`, `health.py`. Env `MOCK=1` keeps fixture behaviour.
- Add `fog obs at time` lookup: store per-day observation series inside each `REPLAY#<date>` item or a `OBS#<date>` item (document choice in `contracts`-compatible way; no contract change).
- Tests: `backend/api/tests/` with moto or a fake table; policy tests for F5.
- **Done when:** tests green; handlers return contract-shaped JSON from a fake table.

### A6 · Numbers + writeup draft (Sunday)
- `docs/numbers.md`: every number the video uses (N mornings, winters, calibration line, benchmark %, buffer median/IQR, p95 from Device B), each with the file it came from.
- `docs/writeup.md`: problem, what we built, where AWS fits (one line per service), validation, honest limits, data sources with links, **AI tools used** (leave a TODO list for humans to complete).
- **Done when:** no number in either file lacks a source path.

---

## Device B sprints

### B1 · SAM template + Makefile
- `template.yaml`: DynamoDB `rykn` (PK, SK strings, PAY_PER_REQUEST); HTTP API with CORS (`*` for now) and default throttling; Lambda layer `EngineLayer` from `engine/` (BuildMethod python3.12; installs only `engine/requirements.txt`, which stays dependency-free so the layer is tiny); five functions (python3.12, 512 MB, 10 s) with handlers `backend/api/<name>.handler`, routes per SPEC §7, env `TABLE_NAME`, `MOCK` (default `"1"`), layer attached, DynamoDB read policy; `IngestLiveFunction` (`backend/ingest_live/handler.handler`, write policy) + EventBridge Scheduler every 15 min, `State` parameter default `DISABLED`; Outputs: API URL, table name.
- `samconfig.toml` (stack `rykn`, ap-south-1, capabilities IAM); `Makefile`: `build`, `deploy`, `test` (`pytest engine backend`), `local` (`sam local start-api`), `tables` (runs `pipeline/build_tables/build.py` then `load.py`).
- **Done when:** `sam validate --lint` passes; `sam build` succeeds (stubs from C0). Sprint report lists the one-time manual deploy command.

### B2 · CI/CD + live METAR ingest
- `.github/workflows/ci.yml`: on PR → Python 3.12, `pip install -e engine -r engine/requirements-offline.txt pytest moto boto3`, `pytest engine backend`; Node 20, `npm ci && npm run build` in `frontend` (skip if no package.json yet).
- `.github/workflows/deploy.yml`: on push to `main` → OIDC `aws-actions/configure-aws-credentials` with role ARN from secret `AWS_DEPLOY_ROLE_ARN`, `sam build && sam deploy --no-confirm-changeset --no-fail-on-empty-changeset`.
- `infra/oidc-role.md`: exact console/CLI steps for the human to create the GitHub OIDC provider + deploy role (trust limited to `jagdish-15/winter-hacks`, branch `main`).
- `backend/ingest_live/handler.py`: fetch the latest VIDP METAR from a free live source (pick one, document endpoint + rate limit in a comment), parse visibility, put `LIVE#VIDP`/`LATEST` {obs_time, vis_m, raw_metar, fetched_at}; tests with the HTTP call mocked.
- **Done when:** workflows are valid YAML; ingest tests pass; Sprint report lists the manual OIDC steps.

### B3 · Frontend scaffold, API client, F1
- `frontend/`: Vite + React + TypeScript + Tailwind + React Router + Recharts. Routes `/`, `/verdict`, `/replay/:date`, `/proof`.
- Vite alias `@contracts` → `../contracts` (read-only import of fixtures).
- `src/api.ts`: typed client for the 5 endpoints, base `VITE_API_URL`; on error or when `VITE_API_URL` empty → fixtures + `console.warn`.
- F1 form (SPEC §2) with "Try Priya's morning" preset, `?preset=priya`, Enter submits, works at 375 px.
- **Done when:** `npm run build` passes; preset → `/verdict` shows fixture data (unstyled OK).

### B4 · Verdict screen F2–F5
- Verdict card: WAIT green / LEAVE red / DECIDE BY amber, word ≥ 48 px, 300 ms slide-in; why line ≥ 18 px; F3 odds % + small Recharts curve + "based on N similar mornings" + low-confidence badge; F4 freshness footer (amber when stale); F5 banner with link; disclaimer footer.
- Deep link `/verdict?preset=priya&t=09:00`; a hidden dev switcher (`?fixture=wait|leave|lowconf`) to show every state.
- **Done when:** all states render from fixtures; `npm run build` passes.

### B5 · Replay F6 + proof F7
- `/replay/:date`: demo dates first, slider + ←/→ step 30 min, `?t=HH:MM`, three columns (airline said — reconstructed / we said / reality), Recharts visibility line + departures bars with the current time marked.
- `/proof`: calibration chart (predicted vs observed with diagonal), benchmark table, N mornings, method, limits, ground-truth label "Departure times from OpenSky ADS-B data (take-off time, not gate time)".
- **Done when:** both render from fixtures; `npm run build` passes.

### B6 · Recording view, Amplify, README, p95
- `?rec=1`: hide dev switcher, 1440×900 friendly layout, type +10%.
- `amplify.yml` (app root `frontend`, build `npm ci && npm run build`, artifacts `dist`); SPA rewrite rule documented for the console.
- `scripts/p95.sh`: 200 warm `POST /v1/verdict` with the Priya request, print p50/p95.
- `README.md`: what it is, live link placeholder, architecture (text diagram), run locally, data sources with links, licence placeholder.
- **Done when:** build passes; script runs against `sam local` or the deployed URL.

---

## Human routine for every sprint (agents never do this)
**Before:**
```bash
git checkout main && git pull
git checkout -b <sprint-id-lowercase>-<slug>       # e.g. a3-engine, b4-verdict-ui
```
**After the agent's Sprint report:**
```bash
git status                                          # only your device's paths should appear
git add <paths from the report>
git commit -m "<SprintID>: <summary>"
git fetch origin && git rebase origin/main          # conflict check
<rerun the sprint's checks>
git push -u origin HEAD
gh pr create --base main --fill                     # or open the PR on github.com
```
**Merge (Jagdish):** `gh pr merge <number> --rebase --delete-branch` — never squash; keeps everyone's dated commits.