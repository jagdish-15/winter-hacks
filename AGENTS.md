# AGENTS.md — rules for every coding agent on this repo

Project: **Ruko Ya Niklo?** — honest fog-delay odds for flyers stranded at Delhi airport (Winter Hacks, WeMakeDevs × AWS).
Read `SPEC.md` for what to build and `SPRINTS.md` for the sprint you are asked to do.

Two devices build in parallel:
- **Device A — Data, engine and API logic** (all Python logic)
- **Device B — Cloud and app** (AWS/SAM, CI, live ingest, frontend)

## How a sprint is started
The human pastes a prompt naming one sprint (C0, A1…A6, B1…B6).
1. Read `SPEC.md` and that sprint's section in `SPRINTS.md` in full before writing code.
2. Do only that sprint's tasks. Do not start the next sprint.
3. Stop when the sprint's "Done when" checks pass.

## Git: agents never touch it
- **Never run any git command** that changes state: no `git add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `stash`, `reset`. Read-only `git status` / `git diff` are fine.
- **Never call the GitHub API or `gh`.** Humans commit, push and open PRs after each sprint.
- At the end of every sprint, print a **Sprint report**:
  1. Files created or changed (paths)
  2. Checks you ran and their results
  3. Manual steps the human must do (console clicks, secrets, values to paste)
  4. A suggested commit message: `<SprintID>: <summary>`

## Hard rules
- **Edit only your device's paths** (table below). Reading any file is fine. If a task truly needs a change outside them, stop and say which file and why.
- **`/contracts/**`, `SPEC.md`, `SPRINTS.md`, `AGENTS.md`, `CLAUDE.md` are frozen** after Sprint C0. Code must match them.
- **No secrets in files.** OpenSky credentials, AWS keys and tokens live in a git-ignored `.env`. Never print their values.
- **Determinism:** no randomness and no LLM in the decision path. Same inputs → same verdict, odds and text.
- **Tests:** engine and handler changes need pytest tests; frontend changes must pass `npm run build`.
- **Runtimes:** Python 3.12; Node 20+. Region `ap-south-1`. Never create NAT Gateways, RDS, EC2, SageMaker endpoints or WAF.

## Ownership
| Device | Owns (may edit) |
|---|---|
| **A** | `/engine/**`, `/notebooks/**`, `/pipeline/**`, `/backend/api/**`, `/data/**`, `/docs/numbers.md`, `/docs/writeup.md` |
| **B** | `/template.yaml`, `/samconfig.toml`, `/Makefile`, `/infra/**`, `/.github/**`, `/backend/ingest_live/**`, `/frontend/**`, `/video/**`, `/scripts/**`, `/README.md`, `/amplify.yml` |
| **C0 only** | `/contracts/**`, `/.gitignore`, folder skeleton, stub files listed in SPRINTS.md C0 |

Interfaces between devices are fixed in C0 and never change: the API contract (`/contracts`), the handler file names and
`handler` functions in `/backend/api`, the DynamoDB table name `rykn` and its keys (SPEC.md §6), and the `rykn_engine`
interface (SPEC.md §5). Device B's cloud deploys whatever is in `/backend/api`; Device A replaces stub internals there.