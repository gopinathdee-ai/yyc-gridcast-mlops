"""Setup check: `python -m gridcast.check`. Prints OK or FAILED, never a secret."""

import sys
from collections.abc import Callable
from datetime import datetime, timedelta

import httpx
import psycopg

from gridcast import ALBERTA
from gridcast.aeso import SourceError, fetch_actual_forecast
from gridcast.config import Settings, load_settings

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


def check_neon(settings: Settings) -> str:
    url = settings.database_url
    if not url:
        raise SourceError("DATABASE_URL is empty in .env")
    if not url.startswith(("postgresql://", "postgres://")):
        raise SourceError("DATABASE_URL must start with postgresql:// (no 'psql' or quotes)")
    try:
        with psycopg.connect(url, connect_timeout=30) as conn:
            version, size = conn.execute(
                "select current_setting('server_version'), pg_database_size(current_database())"
            ).fetchone()
    except psycopg.Error as exc:
        # The driver's message can include the host and user name, so only classify it.
        text = str(exc).lower()
        reasons = {
            "password authentication": "wrong user name or password",
            "translate host name": "host name not found",
            "resolve host": "host name not found",
            "timeout": "timed out",
        }
        reason = next((r for needle, r in reasons.items() if needle in text), type(exc).__name__)
        raise SourceError(f"could not connect: {reason}") from None
    return f"Postgres {version}, {size / 1_000_000:.1f} MB used"


def check_aeso(settings: Settings) -> str:
    yesterday = datetime.now(ALBERTA).date() - timedelta(days=1)
    rows = fetch_actual_forecast(settings.aeso_api_key, yesterday)
    if not rows:
        raise SourceError("AESO answered but returned no rows")
    return f"{len(rows)} hourly rows for {yesterday}"


def check_open_meteo(settings: Settings) -> str:
    params = {
        "latitude": 51.05,
        "longitude": -114.07,
        "hourly": "temperature_2m",
        "forecast_days": 1,
        "timezone": "UTC",
    }
    try:
        response = httpx.get(OPEN_METEO_URL, params=params, timeout=60)
        response.raise_for_status()
        hours = len(response.json()["hourly"]["time"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise SourceError(f"could not read forecast ({type(exc).__name__})") from None
    return f"{hours} forecast hours for Calgary"


CHECKS: dict[str, Callable[[Settings], str]] = {
    "Neon": check_neon,
    "AESO": check_aeso,
    "Open-Meteo": check_open_meteo,
}


def run(settings: Settings, checks: dict[str, Callable[[Settings], str]] = CHECKS) -> int:
    failed = 0
    for name, check in checks.items():
        try:
            print(f"OK      {name}: {check(settings)}")
        except SourceError as exc:
            failed += 1
            print(f"FAILED  {name}: {exc}")
        except Exception as exc:  # unknown errors may carry secrets: show the type only
            failed += 1
            print(f"FAILED  {name}: unexpected {type(exc).__name__}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run(load_settings()))
