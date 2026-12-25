# GridCast (yyc-gridcast-mlops)

A non-commercial MLOps learning project: forecast Alberta Internal Load for the next 24 hours.

- Requirements: [docs/requirements.md](docs/requirements.md)
- Sprint plan and progress tracker: [docs/sprint-plan.md](docs/sprint-plan.md)

**Current state:** documents approved 2026-12-24. Sprints 1 to 3 are done. Baseline MAE to beat: 310 MW (2024-2025). Wait for approval before each later sprint.

Before Sprint 5, explain why MLflow's Model Registry is not used, what the owner would miss learning, and whether it can be used at zero cost.

## Commands (PowerShell, from the repository root)

- Python 3.14.3 in `.venv`; versions pinned in `requirements.txt` (pandas < 3).
- Setup check: `.\.venv\Scripts\python.exe -m gridcast.check`
- Tests and lint: `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\ruff.exe check .`
- Installs are slow on this PC (over 10 minutes for a full one).

## Working with the owner

- They want to learn MLOps and do not write code; you do.
- Windows, PowerShell, VS Code. Give commands in PowerShell.
- One sprint teaches one concept and ends with something they can run. Then explain what was built and why it matters for MLOps, give one experiment, and wait.
- Ask open questions one at a time.
- Update the progress tracker when a sprint's status changes.

## Rules that must not break

- Never print or commit `.env`, `AESO_API_KEY` or `DATABASE_URL`. No secrets in code or git history.
- The repository is public. No raw AESO data in git or offered for download; test data is made up; workflow logs show no data rows.
- Every pipeline step takes an as-of time and reads data only through the as-of access layer.
- AESO's forecast is never a model input and never decides promotion.
- Replay and live results stay in separate schemas.
- 2026 is a hold-out: never choose a model or setting from 2026 scores (requirements M5).
- Store UTC. Use `America/Edmonton` with pinned `tzdata`. Alberta is permanently UTC−6 from mid-2026; earlier years change clocks.
- Live promotion needs the owner's approval by default.
- LightGBM does not run on Vercel: never add it to `api/`.
- Free services only. No Azure, AWS or GCP. No Docker before the optional last sprint. No Prefect.
- AESO's forecast is revised during the day; compare only with a copy saved at issue time (requirements 4.4).
