# GridCast

A non-commercial learning project in MLOps: forecasting Alberta electricity demand for the next 24 hours.

Data: [AESO](https://www.aeso.ca/) (Alberta Electric System Operator) and weather from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Not affiliated with or endorsed by either.

- [Requirements](docs/requirements.md)
- [Sprint plan and progress](docs/sprint-plan.md)

## Setup (Windows PowerShell)

Needs Python 3.14.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # only if you have no .env yet; then fill it in
```

## Commands

```powershell
.\.venv\Scripts\python.exe -m gridcast.check        # can we reach Neon, AESO and Open-Meteo?
.\.venv\Scripts\python.exe -m gridcast.probe_aeso   # what does the AESO API actually return?
.\.venv\Scripts\python.exe -m pytest                # tests (no network, no secrets)
.\.venv\Scripts\python.exe -m gridcast.backfill     # load history into Neon (safe to re-run)
.\.venv\Scripts\python.exe -m gridcast.quality      # missing hours and odd values
.\.venv\Scripts\python.exe -m gridcast.show --as-of "2024-01-12 08:00"   # what was known then
.\.venv\Scripts\python.exe -m gridcast.backtest     # baseline and AESO error, 2024-2025
.\.venv\Scripts\python.exe -m gridcast.snapshot     # write the training data files
.\.venv\Scripts\dvc.exe status                      # do the files match the committed version?
.\.venv\Scripts\dvc.exe pull                        # restore them from local storage
```

## Hosted API (Vercel)

The Vercel project uses **Root Directory** `api` and needs no environment variables yet. Check it at `/health`.

LightGBM does not run on Vercel (its servers lack `libgomp.so.1`), so the API only serves stored results.

## Data versions (DVC)

Git holds `data/training.dvc`, a fingerprint of the training data. The data stays on the owner's PC, because publishing it would publish AESO data. Set the storage folder once:

```powershell
.\.venv\Scripts\dvc.exe remote add --local -d laptop C:\MyApps\gridcast-dvc-store
```
