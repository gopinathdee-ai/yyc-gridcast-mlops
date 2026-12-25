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
```

## Test LightGBM on Vercel

In Vercel, import this repository, set **Root Directory** to `api`, and deploy. No environment variables are needed. Then open `/health/lightgbm` on the deployed address: `"ok": true` means LightGBM works there.
