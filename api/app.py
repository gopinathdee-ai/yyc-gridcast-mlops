"""Sprint 1 test: can LightGBM train and predict on Vercel? Uses no secrets and no real data."""

import platform

from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(title="GridCast API")


@app.get("/")
def root() -> dict:
    return {"service": "gridcast", "python": platform.python_version()}


@app.get("/health/lightgbm", response_model=None)
def lightgbm_health() -> dict | JSONResponse:
    try:
        # Imported here so a missing system library is reported instead of crashing the app.
        import lightgbm as lgb
        import numpy as np

        x = np.arange(200, dtype=float).reshape(-1, 1)
        model = lgb.train(
            {"objective": "regression", "verbose": -1}, lgb.Dataset(x, 2 * x[:, 0]), 20
        )
        prediction = float(model.predict(np.array([[100.0]]))[0])
    except Exception as exc:
        return JSONResponse(
            status_code=500, content={"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]}
        )
    return {
        "ok": True,
        "lightgbm": lgb.__version__,
        "python": platform.python_version(),
        "prediction_for_100": round(prediction, 1),
    }
