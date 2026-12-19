# AGENTS.md — rules for every coding agent on this repo

Project: **Ruko Ya Niklo?** — honest fog-delay odds for flyers stranded at Delhi airport (Winter Hacks, WeMakeDevs × AWS).
Read `SPEC.md` for what to build and `SPRINTS.md` for who builds what, when.

## How a sprint is started
The human types: `Implement Sprint <N> · <XX>` (XX = NE, PA, JA or PR).
1. Read `SPEC.md` and the matching section of `SPRINTS.md` in full before writing code.
2. Do only the tasks listed for that sprint and that person.
3. Stop when the sprint's acceptance checks pass, then print the "Finish" git commands from SPRINTS.md filled in for this sprint.

## Hard rules
- **Edit only the paths owned by that person** (ownership table in SPRINTS.md). Reading any file is fine.
  If a task truly needs a change outside your paths, stop and tell the human which file and why. Do not make the change.
- **`/contracts/**` is frozen after Sprint 0.** Code must match it. Changing it needs the whole team's OK.
- **Never edit `SPRINTS.md`, `SPEC.md` or `AGENTS.md`.** Jagdish updates the status table when he merges.
- **No secrets in git.** OpenSky credentials, AWS keys and tokens live in a git-ignored `.env` or in GitHub OIDC. Never print them.
- **Determinism:** no randomness and no LLM in the decision path. Same inputs → same verdict, odds and text.
- **Small commits** with messages `S<N>-<XX>: <what changed>`. Commit as you go, not one big dump at the end
  (the hackathon checks that history matches the event dates).
- **Tests:** engine changes need pytest tests; frontend changes must pass `npm run build`.
- **Runtime:** Python 3.12 for engine and Lambdas; Node 20+ for the frontend.
- Region `ap-south-1`. Never create NAT Gateways, RDS, EC2, SageMaker endpoints or WAF.

## Where things live
| Path | Owner | What |
|---|---|---|
| `/engine/**`, `/notebooks/**`, `/pipeline/build_tables/**`, `/data/model/**`, `/data/replay/**`, `/data/proof.json`, `/docs/numbers.md` | PA (Pranav) | Python package `rykn_engine`, analysis, table builds |
| `/backend/api/**`, `/pipeline/opensky/**`, `/data/departures/**`, `/contracts/**` (Sprint 0 only), `/docs/writeup.md` | NE (Neevan) | Lambda API handlers, OpenSky pull, API contract |
| `/infra/**`, `/.github/**`, `/scripts/**`, `/backend/ingest_live/**`, `/pipeline/metar/**`, `/data/raw/**`, `/data/labels/**`, root files (`README.md`, `.gitignore`, `Makefile`, `template.yaml`, `samconfig.toml`) | JA (Jagdish) | AWS, SAM, CI/CD, live ingest, METAR download, merging |
| `/frontend/**`, `/video/**` | PR (Prerana) | React app, HyperFrames video assets |
