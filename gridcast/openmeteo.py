"""Past temperature forecasts from Open-Meteo (GFS model). Weather data: CC BY 4.0."""

import time
from datetime import date

import httpx
import pandas as pd

from gridcast.aeso import SourceError

PREVIOUS_RUNS = "https://previous-runs-api.open-meteo.com/v1/forecast"
STITCHED = "https://historical-forecast-api.open-meteo.com/v1/forecast"


def _hourly(url: str, lat: float, lon: float, start: date, end: date, names: str) -> pd.DataFrame:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": names,
        "models": "gfs_seamless",
        "timezone": "UTC",
    }
    problem = "no attempt made"
    for attempt in range(4):
        if attempt:
            time.sleep(30 * attempt)  # the archive is sometimes very slow
        try:
            response = httpx.get(url, params=params, timeout=300)
            if response.status_code == 200:
                frame = pd.DataFrame(response.json()["hourly"])
                frame["time"] = pd.to_datetime(frame["time"], utc=True)
                return frame.rename(columns={"time": "hour_start"})
            problem = f"HTTP {response.status_code}"
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            problem = type(exc).__name__
    raise SourceError(f"Open-Meteo failed for {start} to {end}: {problem}")


def previous_runs(lat: float, lon: float, start: date, end: date) -> pd.DataFrame:
    names = "temperature_2m_previous_day1,temperature_2m_previous_day2"
    frame = _hourly(PREVIOUS_RUNS, lat, lon, start, end, names)
    return frame.rename(
        columns={
            "temperature_2m_previous_day1": "temp_day1",
            "temperature_2m_previous_day2": "temp_day2",
        }
    )


def stitched(lat: float, lon: float, start: date, end: date) -> pd.DataFrame:
    frame = _hourly(STITCHED, lat, lon, start, end, "temperature_2m")
    return frame.rename(columns={"temperature_2m": "temp_stitched"})
