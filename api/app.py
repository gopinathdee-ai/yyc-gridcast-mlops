"""The hosted GridCast API. It only reads stored results; it never trains or runs models.

LightGBM is deliberately not used here: Vercel lacks the system library it needs (libgomp.so.1).
Forecasts are made by scheduled jobs and saved to the database.
"""

import platform

from fastapi import FastAPI

app = FastAPI(title="GridCast API")


@app.get("/")
def root() -> dict:
    return {"service": "gridcast", "python": platform.python_version()}


@app.get("/health")
def health() -> dict:
    return {"ok": True}
