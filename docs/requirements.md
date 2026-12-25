# GridCast: requirements

Status: **approved 2026-12-24**.

## 1. Purpose

Learn MLOps by building an app that forecasts Alberta electricity demand for the next 24 hours. Claude writes the code; the project owner runs it, experiments and decides. It is a non-commercial learning project.

**Success means** that the pipeline runs on a schedule without your PC, every forecast can be traced to the model and data that produced it, and you can explain why a model was promoted, rejected or rolled back. Beating the baseline matters; beating AESO is not required.

## 2. Terms used

| Term | Meaning |
|---|---|
| AIL | Alberta Internal Load, the hourly demand being forecast (MW) |
| Issue time | The moment a forecast is made |
| As-of time | A pipeline step may only use data that was available at this moment |
| Baseline | Demand in the same local hour one week earlier |
| Champion | The model currently making forecasts |
| Candidate | A newly trained model waiting to be judged |
| MAE / MAPE | Average error in MW / in percent |

## 3. Data sources

Checked on 2026-12-24, including with our API key. "Unverified" items are tested later.

### 3.1 AESO Actual Forecast Report

- `GET https://apimgw.aeso.ca/public/actualforecast-api/v1/load/albertaInternalLoad`
- Parameters `startDate` and optional `endDate` (`yyyy-MM-dd`); key in the `API-KEY` header.
- Fields: `begin_datetime_utc`, `begin_datetime_mpt`, `alberta_internal_load`, `forecast_alberta_internal_load`.
- History from 2000-01-01 (actual and forecast). Data changes about once an hour; responses are cached for 5 minutes.
- One request returned 366 days; 732 days was refused (HTTP 400). Fetch in blocks of a year or less.
- The API returns future forecasts: at 20:42, today plus the next two full days.
- UTC and local timestamps agree across the 2025 and 2026 clock changes; from 2026-11-01 the offset stays −6.
- Actual demand appears after each hour ends. Data is unreconciled.
- AESO says the forecast is produced about 7:00 AM. It is **also revised during the day**: on 2026-12-24, 14 of 30 values changed in about 70 minutes.
- The public web report shows less of the future than the API (today plus 6 hours), so the app uses the API.
- Unverified: rate limit, and how far ahead the API reaches at 8 AM.
- Terms: non-commercial, personal or educational use; keep copyright notices; other use needs written permission ([terms](https://www.aeso.ca/legal/)). They do not mention the API specifically.

### 3.2 Open-Meteo

| API | Use here | Coverage for Calgary (temperature) |
|---|---|---|
| Previous Runs | Training and replay: forecasts as issued 1 or 2 days earlier | GFS **temperature only** from 2021-03-24; GFS humidity, wind, solar and cloud from 2024-01-19. No day-ahead GFS values for 48 hours in December 2023 or for 1–18 January 2024 |
| Forecast | Live mode | Current |
| Historical Forecast | Not used for scoring: it stitches very short-range forecasts, so it is optimistic | From 2018 (GFS) |

- Free limits: 10,000 calls a day, 5,000 an hour, 600 a minute. Non-commercial only; credit required (CC BY 4.0).
- Stitched Historical Forecast has no gaps for temperature, wind or solar since 2018.
- `previous_day1` is the value predicted 24 hours before the target hour ([docs](https://open-meteo.com/en/docs/previous-runs-api)). Unverified: the 6-hour publication delay in T5. The archive can respond very slowly, so backfills must retry.

### 3.3 Alberta time

Alberta reportedly moved to permanent UTC−6 in June 2026; AESO's data shows no repeated hour on 2026-11-01. Earlier years still change clocks twice a year.

## 4. Functional requirements

### 4.1 Time and as-of rules

- **T1** Store every timestamp in UTC. An hour is identified by its start time in UTC.
- **T2** Use `America/Edmonton` with a pinned, current `tzdata` for calendar features, schedules and display. A test checks the offset before and after June 2026.
- **T3** AESO labels web-report hours by hour *ending*; convert to hour start on the way in.
- **T4** Every pipeline step takes `--as-of`. All data is read through one access layer that filters by availability, so a step cannot see later data.
- **T5** Availability rules (configurable):
  - Actual demand for an hour is available 60 minutes after the hour ends.
  - A weather forecast is available 6 hours after its model run starts. For each target hour, use the freshest stored offset (1 or 2 days) that had been published by the issue time.
- **T6** Baseline: same local clock hour 7 days earlier. If that hour does not exist, use 168 hours earlier; if it occurred twice, use the first.

### 4.2 Forecast

- **F1** 24 hourly values starting at the issue time.
- **F2** Issue times are a setting. Default: once a day at 08:00 Alberta time. Hourly must need only a settings change.
- **F3** One LightGBM model with hours-ahead as an input.
- **F4** Inputs: calendar and Alberta holidays; recent actual demand available at the issue time; weather forecasts.
- **F5** AESO's forecast is **never** a model input. It is stored in its own table that feature code does not read, and a test enforces this.
- **F6** Every stored forecast records its issue time, model version, mode and creation time.

### 4.3 Modes

- **M1 Replay:** steps through history one issue time at a time, running the same code as live, with the same as-of rules.
  - Initial training data: March 2021 (weather starts on the 24th) to December 2023. Under P1 and P2 the first model trains on data up to early December and is judged on the last 28 days of 2023.
  - Replay: 1 January 2024 to yesterday. The first replay is possible in Sprint 6.
  - Weather (decided 2026-12-24): temperature is the only weather input at first. Where a day-ahead value is missing, a stitched Historical Forecast value stands in, stored separately and marked; scores on those hours are labelled optimistic.
- **M2 Live:** runs on current data and stores what it fetched.
- **M3** Replay and live results are kept in separate database schemas. Each replay has a run ID.
- **M4** Replay limitation: it uses the latest values of actual demand, since earlier versions of history are not available.
- **M5** Hold-out: 2026 is the final test. Model choices and settings (inputs, training options, promotion and retraining thresholds) are tried and compared on data before 1 January 2026 only. Replay still runs to today, and automatic retraining and promotion work as usual inside 2026, but its scores are not used to choose anything. Run the final test once, after the design is frozen; if something is changed because of it, say so wherever the 2026 result is reported.

### 4.4 Comparison with AESO

- **C1** Live: at each issue time, save a copy of AESO's forecast. Score both forecasts only on the hours that copy covers, and show the hour count.
- **C2** Replay: show AESO's historical values only as "latest revision, probably favourable to AESO". Never present it as like for like.
- **C3** AESO never affects whether a model is promoted.
- **C4** A live run that starts more than 60 minutes after its issue time is marked late and left out of official scores.

### 4.5 Training and promotion

- **P1** A candidate is trained only on data older than the last 28 days and judged on those 28 days.
- **P2** The model that was judged is the one deployed; it is not retrained afterwards. This guarantees the champion never trained on the days used to compare it.
- **P3** A candidate passes if its MAE is at least 2% lower than the champion's **and** lower than the baseline's, over all 24 hours. The first model only has to beat the baseline.
- **P4** Live promotion needs your approval. A setting switches to automatic later.
- **P5** Replay promotes automatically with the same checks.
- **P6** Every decision is logged with both scores, the baseline score, the date window and a plain-language reason.
- **P7** You can roll back to any earlier champion with one command. Old models are kept.

### 4.6 Monitoring and retraining

A candidate is trained when any of these happens, at most once every 7 days:

- **R1** Champion's MAE over the last 14 days is more than 20% above its MAE when promoted.
- **R2** Champion does worse than the baseline over the last 7 days.
- **R3** Evidently reports input drift, compared with the same season in the training data, for 7 days running.
- **R4** The champion is more than 56 days old.

The thresholds are starting guesses. Replay is where we tune them.

### 4.7 API and dashboard

- **D1** FastAPI serves stored results. Scheduled jobs make the forecasts; the API does not train or run models, and does not include LightGBM.
- **D2** The Next.js dashboard in `/dashboard` is read-only: recent actual demand, your forecast, AESO's forecast, summary scores, champion history, and the age of the last run.
- **D3** No download feature. Endpoints returning AESO values require a server-side token held by the dashboard and return at most the last 14 days.
- **D4** The dashboard credits AESO and Open-Meteo, keeps AESO's copyright notice, and says it is a non-commercial learning project.

## 5. Public repository and security

- **S1** Secrets live only in `.env` (ignored by git), GitHub Actions secrets and Vercel environment variables.
- **S2** No raw AESO data in git, in build artifacts or offered for download. Tests use made-up data.
- **S3** Workflow logs are public: print counts and scores, never data rows, keys or connection strings.
- **S4** Workflows that use secrets never run on pull requests from forks.
- **S5** The API connects to the database with a read-only role.
- **S6** GitHub secret scanning with push protection stays on.

## 6. Where things live

Scheduled jobs run on GitHub's machines and cannot reach your PC, so anything they need is hosted.

| Thing | While developing | Once hosted |
|---|---|---|
| Code | Your PC and GitHub | GitHub (public) |
| Source data and results | Neon (from the start) | Neon |
| Training snapshots (DVC) | Folder on your PC | Stays on your PC; jobs rebuild from Neon and log a data fingerprint |
| Model files and champion history | Neon registry tables | Neon |
| MLflow runs (settings and scores) | Separate Neon database | Same; view with the MLflow UI on your PC |
| Scheduled pipelines | Run by hand | GitHub Actions |
| API and dashboard | localhost | Vercel Hobby (two projects, one repository) |

Why this way:

- **No MLflow server.** MLflow writes straight to Postgres, so nothing needs hosting.
- **Own small registry.** Model files are small. Storing them in Neon avoids a file store that MLflow's registry would need.
- **DVC stays local.** A public copy would publish AESO data.

## 7. Tools

| Tool | Decision |
|---|---|
| Python in a virtual environment, pinned versions | **Python 3.14.3**, exact versions in `requirements.txt`. **pandas 2.3.3**: Evidently 0.7.23 fails with pandas 3. Vercel lets us choose 3.14, not the exact patch version |
| LightGBM, MLflow, FastAPI, GitHub Actions, Evidently | Yes |
| DVC | Keep, in a small role. It teaches data versioning but the app would work without it |
| Prefect | **No.** Command-line steps run by GitHub Actions are enough |
| Docker | Optional final sprint |
| pytest, ruff | Added for tests and code checks |

## 8. Free-tier limits and risks

| Risk | Plan |
|---|---|
| **Confirmed 2026-12-24:** LightGBM cannot load on Vercel (`libgomp.so.1` is missing) | Keep LightGBM out of the API (D1). Forecasts are made in GitHub Actions, where it works |
| GitHub schedules can run late | Issue time is passed in; late runs are marked (C4) |
| GitHub disables schedules in public repositories after 60 days without activity | Dashboard shows age of last run; re-enable by hand |
| Neon free plan (its FAQ lists 1 GB storage and 100 compute-hours a month per project) | 7.8 MB used now; expected data is well within it |
| AESO may publish less at 8 AM than we saw in the evening | The hour count is shown with every comparison (C1) |
| AESO terms do not address redistribution through apps | Limited display only (D3). Ask info@aeso.ca if in doubt |

## 9. Defaults I chose (change any)

| Setting | Default |
|---|---|
| Weather locations | Calgary, Edmonton, Fort McMurray, Red Deer, Lethbridge, Grande Prairie, Medicine Hat, weighted roughly by population |
| Weather model | GFS, for the longer history; GEM is a later experiment |
| Weather inputs | Temperature only at first (see M1); humidity, wind, solar and cloud as a later experiment |
| Issue time | 08:00 Alberta, once a day |
| Replay start | 2024-01-01 |
| Judging window / required improvement | 28 days / 2% |
| Dashboard window | 14 days |

## 10. Out of scope

Price forecasting, user accounts, paid services, Azure, AWS, GCP, and anything commercial.
