# GridCast: sprint plan and progress

Requirements: [requirements.md](requirements.md). Codes like T4 or P3 refer to it.

## How each sprint ends

1. You run something.
2. Claude explains what was built and why it matters for MLOps.
3. Claude gives you one experiment to try.
4. Claude waits for your go-ahead.

## Progress tracker

| # | Sprint | MLOps concept | Status |
|---|---|---|---|
| 0 | Planning | Requirements first | Done (approved 2026-12-24) |
| 1 | Setup and early risk tests | Reproducible environments and secrets | Done (2026-12-24) |
| 2 | Data pipeline | Point-in-time data and validation | Done (2026-12-24) |
| 3 | Baseline and evaluation | Benchmarks and data versioning | Done (2026-12-24) |
| 4 | First model | Experiment tracking | Not started |
| 5 | Registry and promotion | Gated releases and rollback | Not started |
| 6 | Replay | Simulating production | Not started |
| 7 | Monitoring and retraining | Drift and performance monitoring | Not started |
| 8 | Live and scheduled | CI/CD and scheduled pipelines | Not started |
| 9 | Hosted API | Model serving | Not started |
| 10 | Dashboard | Observability | Not started |
| 11 | Docker (optional) | Portable environments | Optional |

## Sprint details

### Sprint 1: setup and early risk tests
- **Build:** virtual environment with pinned versions; settings from `.env`; fuller `.gitignore`; a basic test workflow on GitHub; a tiny FastAPI function on Vercel that loads LightGBM; AESO probes for future hours, date range limit and revisions.
- **You do first:** AESO key and Neon connection string in `.env`; create a free Vercel account.
- **You run:** a setup check that reports OK or failed for Neon, AESO and Open-Meteo.
- **Done when:** all three pass, we know whether LightGBM works on Vercel, and the AESO unknowns are recorded in the requirements.
- **Experiment:** set a wrong key for one run and see how the check fails.
- **Result:** all three checks pass. LightGBM does not run on Vercel, so the hosted API only serves stored results.

### Sprint 2: data pipeline
- **Build:** database tables; backfill of demand, AESO forecast and weather forecasts; the as-of access layer (T1–T6); data quality checks; time-change tests.
- **Decided:** temperature is the only weather input at first; gaps are filled with stitched forecasts and marked (requirements M1).
- **You run:** a backfill, then an inspection command for any as-of time.
- **Done when:** history is loaded, missing hours are reported, and tests show nothing later than the as-of time is returned.
- **Experiment:** inspect the data as of 08:00 and 09:00 on one day and compare.

### Sprint 3: baseline and evaluation
- **Build:** same-hour-last-week baseline; scoring by hour ahead, season and holiday; versioned training snapshot with DVC. Scoring leaves out 2026 unless the final test is asked for (M5).
- **You run:** a backtest that prints baseline error, and AESO's labelled as C2 requires.
- **Done when:** the number to beat is known and the dataset can be restored from its version.
- **Experiment:** find the baseline's worst week and work out why.
- **Result (2024–2025, issued 08:00):** baseline MAE 310 MW (MAPE 3.00%). AESO's latest revision: 34 MW.

### Sprint 4: first model
- **Build:** features, LightGBM training, MLflow logging to Neon.
- **You run:** a training run, then the MLflow UI.
- **Done when:** the model is compared with the baseline on 28 days it did not train on.
- **Experiment:** remove the weather inputs and compare.

### Sprint 5: registry and promotion
- **Build:** model registry, champion pointer, promotion checks, approval, rollback, decision log (P1–P7).
- **You run:** train a candidate, read its report, approve it, roll back.
- **Done when:** a worse model is rejected with a clear reason.
- **Experiment:** set the required improvement to 0% and then 10%.

### Sprint 6: replay
- **This is the first sprint where you can run a replay.** Sprints 3 and 4 give backtests of single periods.
- **Build:** replay loop with run IDs, automatic promotion, separate schema. A candidate is trained every 28 simulated days until Sprint 7 adds the real triggers.
- **You run:** a replay from 2024 to now.
- **Done when:** daily forecasts, scores and promotion decisions are stored, and live tables are untouched.
- **Experiment:** compare daily with hourly issue times over one month.

### Sprint 7: monitoring and retraining
- **Build:** rolling error, Evidently drift checks, the retraining triggers (R1–R4).
- **You run:** a replay that records why each retraining happened.
- **Done when:** every candidate has a named trigger.
- **Experiment:** turn off drift triggers and see whether accuracy changes.

### Sprint 8: live and scheduled
- **Build:** live mode, AESO forecast copies, scheduled workflows, manual approval workflow, late-run handling.
- **You do first:** add the GitHub Actions secrets.
- **You run:** a live forecast by hand, then watch a scheduled one.
- **Done when:** a forecast appears with your PC switched off.
- **Experiment:** change the issue time to hourly for one day.

### Sprint 9: hosted API
- **Build:** FastAPI endpoints, read-only database role, protected AESO endpoints (D1, D3), Vercel deployment.
- **You run:** the API locally, then on its public address.
- **Done when:** the public API returns the latest forecast and refuses AESO values without the token.
- **Experiment:** roll back a model and see which version the API reports after the next run.

### Sprint 10: dashboard
- **Build:** the Next.js dashboard (D2–D4).
- **You run:** it locally, then on Vercel.
- **Done when:** it shows forecasts, scores, champion history, run age and credits.
- **Experiment:** find a bad day on the dashboard and trace it to its model and inputs.

### Sprint 11: Docker (optional)
- **Build:** a container for the pipeline.
- **You run:** a replay inside the container.
- **Experiment:** run it on a different Python version outside and inside the container.
