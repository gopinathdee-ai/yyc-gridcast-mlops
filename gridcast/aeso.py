"""Minimal client for the AESO Actual Forecast Report."""

from datetime import date
from typing import Any

import httpx

URL = "https://apimgw.aeso.ca/public/actualforecast-api/v1/load/albertaInternalLoad"


class SourceError(Exception):
    """A data source could not be read. The message is safe to print."""


def find_rows(payload: Any) -> list[dict]:
    """Return the list of hourly rows, however deeply the response wraps it."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("return", "Actual Forecast Report"):
            if key in payload:
                return find_rows(payload[key])
    raise SourceError("AESO response has an unexpected shape")


def fetch_actual_forecast(
    api_key: str, start: date, end: date | None = None, client: httpx.Client | None = None
) -> list[dict]:
    if not api_key:
        raise SourceError("AESO_API_KEY is empty in .env")
    params = {"startDate": start.isoformat()}
    if end is not None:
        params["endDate"] = end.isoformat()
    get = client.get if client else httpx.get
    try:
        response = get(URL, params=params, headers={"API-KEY": api_key}, timeout=120)
    except httpx.HTTPError as exc:
        raise SourceError(f"could not reach AESO ({type(exc).__name__})") from None
    if response.status_code != 200:
        hint = " (is the key correct and subscribed?)" if response.status_code == 401 else ""
        raise SourceError(f"AESO returned HTTP {response.status_code}{hint}")
    return find_rows(response.json())
