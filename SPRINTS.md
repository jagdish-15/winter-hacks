# SPRINTS.md — Ruko Ya Niklo? build plan

Each person works only in their own folders (see AGENTS.md), so four people and four agents can build at the same time
and merges never touch the same file. Start any sprint by telling your agent:

> Read AGENTS.md, SPEC.md and SPRINTS.md. Implement Sprint <N> · <XX>.

People: **NE** Neevan · **PA** Pranav · **JA** Jagdish (also merge owner) · **PR** Prerana

## Status (Jagdish updates this table when he merges; agents never edit this file)
| Sprint | NE | PA | JA | PR |
|---|---|---|---|---|
| 0 · Sat 12:30–13:00 | ☐ | ☐ | ☐ | ☐ |
| 1 · Sat 13:00–14:00 | ☐ | ☐ | ☐ | ☐ |
| Gate · Sat 14:00 go/no-go | ☐ | | | |
| 2 · Sat 14:00–18:00 | ☐ | ☐ | ☐ | ☐ |
| 3 · Sat 18:00–21:00 | ☐ | ☐ | ☐ | ☐ |
| 4 · Sat 21:00–23:00 + FREEZE | ☐ | ☐ | ☐ | ☐ |
| 5 · Sun 08:00–10:00 | ☐ | ☐ | ☐ | ☐ |
| 6 · Sun 10:00–20:00 record, edit, submit | ☐ | ☐ | ☐ | ☐ |

---

## Git workflow (same for every sprint)

One repo (the hackathon repo). It can stay **private while building** and go **public before submission**; history is kept.
No separate staging repo: branches + pull requests already show conflicts before anything reaches `main`,
and copying work between repos rewrites commit dates, which is risky under the "history must match the event dates" rule.

**Start a sprint**
```bash
git checkout main && git pull
git checkout -b s<N>-<xx>-<slug>          # e.g. s2-pa-engine
```
**While working** — commit small, only your paths:
```bash
git add <your paths>
git commit -m "S<N>-<XX>: <what changed>"
```
**Finish a sprint (this is the merge-conflict check)**
```bash
git fetch origin
git rebase origin/main                    # conflicts show up HERE, on your machine
# if conflicts: fix only files you own, then: git add <file> && git rebase --continue
<run your sprint's checks again>
git push -u origin HEAD
gh pr create --base main --fill           # or open the PR on github.com
```
**Jagdish merges** (keeps everyone's dated commits — never squash):
```bash
gh pr merge <number> --rebase --delete-branch
```
CI (from Sprint 1 · JA) runs engine tests and the frontend build on every PR, and deploys on every merge to `main`.

---

## Sprint 0 · Sat 12:30–13:00 · scaffolding and the contract

**JA — repo scaffold (do first, push by 12:45)**
- Create the folder skeleton with a `.gitkeep` in each: `engine/`, `notebooks/`, `pipeline/{metar,opensky,build_tables}/`, `backend/{api,ingest_live}/`, `infra/`, `frontend/`, `video/`, `contracts/fixtures/`, `data/{raw,labels,departures,model,replay}/`, `docs/`, `.github/workflows/`.
- Root: `.gitignore` (Python, Node, `.env*`, `.aws-sam/`, `node_modules/`, `data/raw/*.csv` large files), `README.md` stub, `AGENTS.md`, `CLAUDE.md`, `SPEC.md`, `SPRINTS.md`.
- Optional: `CODEOWNERS` mapping the ownership table to GitHub usernames; protect `main` (PR required).
- ✅ Done when: everyone can `git clone` and sees the skeleton.

**NE — API contract and fixtures (after JA's push)**
- `contracts/api.md`: the five endpoints, request and response shapes exactly as in SPEC.md §7.
- `contracts/fixtures/`: `request_priya.json`, `verdict_priya.json`, `conditions.json`, `replay_demo.json` (8 steps, 06:00–15:00 every 30 min, plausible placeholder values), `proof.json`, `health.json`. Mark every number `"_placeholder": true` at the top level.
- ✅ Done when: fixtures are valid JSON and match SPEC.md field names. **Contract frozen after this merge.**

**PA** — no repo work yet: load METAR locally in a notebook (Sprint 1 starts the real work).
**PR** — no repo work yet: sketch the 4 screens on paper or Figma from SPEC.md §2 and §8.

---

## Sprint 1 · Sat 13:00–14:00 · foundations

**JA — AWS, infra, CI, METAR archive**
- AWS (console, not code): Budgets alerts $5 and $20; IAM user per teammate; no Organizations.
- `template.yaml` (SAM): DynamoDB table `rykn` (PK/SK strings, on-demand); HTTP API with CORS and throttling; Lambda layer from `/engine` (`AWS::Serverless::LayerVersion`, BuildMethod python3.12) so handlers can `import rykn_engine`; placeholder functions for `backend/api` handlers (verdict, conditions, replay, proof, health) and `backend/ingest_live`; EventBridge Scheduler every 15 min → ingest_live (disabled until Sprint 2).
- `.github/workflows/ci.yml`: on PR → `pytest engine`, `npm ci && npm run build` in `frontend`. `.github/workflows/deploy.yml`: on push to `main` → `sam build && sam deploy` via OIDC role (no stored keys).
- `pipeline/metar/download.py`: pull VIDP METAR from the Iowa Environmental Mesonet ASOS download (all winters available, Nov–Feb) → `data/raw/vidp_metar.csv` locally and to S3 `s3://<bucket>/raw/`. Share the file with PA immediately.
- ✅ Done when: `sam deploy` works from CI; `GET /v1/health` returns placeholder JSON; PA has the METAR CSV.

**NE — OpenSky pull + mock API**
- `pipeline/opensky/pull.py`: token via OpenSky client credentials from `.env`; `pull(date)` → `data/departures/raw/<date>.json`; never re-pull a saved date; sleep between calls; on 429 wait `X-Rate-Limit-Retry-After-Seconds`.
- `pipeline/opensky/resumption.py`: filter to passenger-airline callsigns; 30-min IST slot counts; clear-day median per slot; `departures_resumed(date)` per SPEC §4 → `data/departures/resumption.json`.
- Check depth: try a date in Jan 2024; record the earliest date that works in `data/departures/README.md`.
- `backend/api/*.py`: each handler returns its fixture from `/contracts/fixtures` (mock mode, env `MOCK=1`).
- ✅ Done when: 3 sample days pulled; resumption.json has those 3 days; handlers return fixtures locally (`sam local start-api`).

**PA — go/no-go analysis**
- `notebooks/01_fog_episodes.ipynb`: parse METAR (visibility, time IST), build fog episodes per SPEC §4, list all fog mornings → `data/model/fog_days.csv` (give the list to NE for the bulk pull).
- Test 1: among mornings with fog at 09:00, share cleared by 12:00 vs lasting past 15:00.
- Test 2 (with NE's 3+ days): does fog clearing roughly track departures resumed?
- ✅ Done when: a one-paragraph go/no-go note in `notebooks/GO_NO_GO.md` with both numbers.

**PR — frontend scaffold + F1**
- `frontend/`: Vite + React + TypeScript + Tailwind + React Router + Recharts. Routes `/`, `/verdict`, `/replay/:date`, `/proof` (stubs).
- `src/api.ts`: client for the 5 endpoints; base URL from `VITE_API_URL`; on any error fall back to bundled fixtures (import from `../contracts/fixtures` via a Vite alias, read-only) and `console.warn`.
- F1 form per SPEC §2 with "Try Priya's morning" preset and `?preset=priya` deep link; Enter submits.
- ✅ Done when: `npm run build` passes; submitting the preset shows the fixture verdict JSON on `/verdict` (unstyled is fine).

## Gate · Sat 14:00 · go/no-go (whole team, 10 min)
Both tests pass → continue. Either fails → switch to Baraat Control Room (new SPRINTS file needed).

---

## Sprint 2 · Sat 14:00–18:00 · the core

**PA — engine package**
- `engine/pyproject.toml` (package `rykn_engine`), `engine/rykn_engine/`: `metar.py` (parse), `episodes.py`, `survival.py` (Kaplan–Meier via `lifelines`, conditional on fog persisting at query hour, censor at 18:00, merge cells with n < 15), `buffer.py` (median + IQR from `data/departures/resumption.json`), `verdict.py` (`compute_verdict` exactly per SPEC §3), `tables.py` (`JsonTables`).
- `engine/tests/`: every edge case in SPEC §3, plus "same input → same output".
- `pipeline/build_tables/build.py`: writes `data/model/tables.json` (CURVE + MODEL items); `load.py`: batch-writes items to DynamoDB table from env `TABLE_NAME`. `make tables` target is JA's Makefile — tell JA the command.
- ✅ Done when: `pytest engine` green; `compute_verdict` on `request_priya.json` returns a valid response shape.

**NE — real API + F5 + bulk pull**
- Bulk pull every date in PA's `fog_days.csv` + ~20 clear days; rerun `resumption.py`.
- `backend/api/tables_dynamo.py`: `DynamoTables` implementing the `Tables` protocol.
- `backend/api/verdict.py`: validate input (400s), get conditions (`now` → stored obs; else `LIVE#VIDP`), call `compute_verdict`, add `free_choice` (`backend/api/policy.py`, F5 rules exactly per SPEC §2) and `conditions`; `MOCK=1` still returns fixtures.
- `backend/api/conditions.py`: read `LIVE#VIDP`, compute `age_min`, `stale` (> 60).
- ✅ Done when: deployed `POST /v1/verdict` returns a real verdict for the Priya request; policy unit tests pass.

**JA — live ingest, deploy, Amplify, labels**
- `backend/ingest_live/handler.py`: fetch latest VIDP METAR from a free live feed (confirm endpoint + rate limit first), parse visibility, write `LIVE#VIDP`. Enable the Scheduler.
- `Makefile`: `make tables` (runs PA's build + load), `make deploy`, `make test`.
- Amplify Hosting connected to the repo, app root `frontend/`, env `VITE_API_URL`.
- `data/labels/news_labels.csv`: 5 fog mornings from news reports — date, "departures resumed around", source URL (cross-check for NE's OpenSky numbers).
- ✅ Done when: `GET /v1/conditions` shows a fresh real observation; Amplify URL serves the app.

**PR — verdict screen**
- F2 verdict card (WAIT green / LEAVE red / DECIDE BY amber, 48 px+, 300 ms slide-in), why line, F3 odds % + small curve + "based on N mornings" + low-confidence state, F4 freshness footer (amber when stale), F5 banner.
- Deep link `/verdict?preset=priya&t=09:00`; `?rec=1` recording view; footer disclaimer.
- ✅ Done when: all verdict states render from hand-edited fixture variants (WAIT, LEAVE, DECIDE_BY, low confidence, stale).

---

## Sprint 3 · Sat 18:00–21:00 · replay, proof, integration

**PA — replay + benchmark**
- `rykn_engine/replay.py`: `replay_morning` per SPEC §5 (only information available at each step).
- `pipeline/build_tables/replay.py`: generate `data/replay/<date>.json` for every fog morning with departures data; pick the 1–2 clearest stories for the demo and tell PR + NE the dates.
- `pipeline/build_tables/proof.py`: leave-one-winter-out calibration (Brier, reliability bins), buffer leave-one-day-out error, decision benchmark → `data/proof.json`; load REPLAY + BENCH items.
- ✅ Done when: proof.json has real numbers; demo dates chosen.

**NE — remaining endpoints + integration tests**
- `backend/api/replay.py`, `proof.py`, `health.py` (model version, last live fetch, item counts).
- `backend/api/tests/test_deployed.py`: hit the deployed API with the Priya request and each replay date; assert shapes match contracts.
- ✅ Done when: all 5 endpoints live and tests green against the deployed URL.

**JA — production wiring**
- Powertools logging + metrics in all handlers' shared config (template only; coordinate with NE if a handler import is needed).
- `scripts/p95.sh`: 200 warm calls to `/v1/verdict`, print p95; send the number to PA for `docs/numbers.md`.
- CORS locked to the Amplify domain; API throttling on.
- ✅ Done when: Amplify app talks to the real API with no console errors; p95 measured.

**PR — replay + proof screens**
- F6 `/replay/:date`: date picker (demo dates first), slider + arrow keys (30 min), three columns (airline said / we said / reality), visibility line with departures bars (Recharts), `?t=` deep link.
- F7 `/proof`: calibration chart, benchmark table, N, method, limits, ground-truth label ("Departure times from OpenSky ADS-B data; take-off time, not gate time").
- ✅ Done when: both screens work against the real API and fall back to fixtures offline.

---

## Sprint 4 · Sat 21:00–23:00 · bug bash, then FEATURE FREEZE at 23:00
Everyone: walk the full demo path on the **deployed** site on a phone and a laptop; fix bugs only in your own paths.
- **PR**: polish spacing and type for recording; check 375 px and 1440×900 (`?rec=1`).
- **NE**: input validation edge cases; error messages readable.
- **PA**: sanity-check every number shown against the notebooks.
- **JA**: merge everything, tag `v1.0-freeze`, confirm `/v1/health` green.
After 23:00: no new features. Bug fixes only, each as its own small PR.

---

## Sprint 5 · Sun 08:00–10:00 · numbers, writeup, video assets
- **PA**: final model numbers plus JA's p95 into `docs/numbers.md` — the only source of numbers for the script (N mornings, calibration, benchmark %, buffer).
- **NE**: `docs/writeup.md` — problem, what we built, where AWS fits (one line per service), validation, limits, **list of AI tools used** (Claude Code, Antigravity, Claude chat, any others).
- **JA**: `README.md` — what it is, live link, architecture image, how to run locally, data sources with links, licence.
- **PR**: `video/` HyperFrames compositions: departure-board intro (0:00–0:15), DGCA/Fog Care cards (0:15–0:35), insight + title (0:35–0:50), architecture (2:15–2:35), outro (2:35–2:50).
**10:00 script lock** with the real numbers from `docs/numbers.md`.

## Sprint 6 · Sun 10:00–20:00 · record, edit, submit (no code)
- 10:00–13:00 record screen takes from deep links (Screen Studio on a Mac, otherwise Cap or Recordly), `/v1/health` before every take.
- 13:00–17:00 edit, voice-over, captions; export under 3:00; YouTube public or unlisted; open the link in a signed-out browser.
- 17:00–20:00 repo public, README + writeup final, live link checked signed-out, submit. Buffer until midnight.
