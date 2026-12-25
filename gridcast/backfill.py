"""Load history into the database: `python -m gridcast.backfill [--as-of ...]`.

Safe to run again: complete blocks are skipped, so an interrupted run just continues.
"""

import argparse
import sys
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from gridcast import ALBERTA, openmeteo
from gridcast.aeso import SourceError, fetch_actual_forecast
from gridcast.config import load_settings
from gridcast.db import connect, create_tables, upsert
from gridcast.locations import LOCATIONS
from gridcast.timeutil import parse_as_of

DEMAND_START = date(2020, 1, 1)
WEATHER_START = date(2021, 3, 24)  # first day-ahead temperature forecasts


def blocks(start: date, end: date, days: int) -> Iterator[tuple[date, date]]:
    """Split start..end (both included) into pieces of at most `days` days."""
    while start <= end:
        last = min(start + timedelta(days=days - 1), end)
        yield start, last
        start = last + timedelta(days=1)


def number(text) -> float | None:
    cleaned = str(text if text is not None else "").replace(",", "").strip()
    return None if cleaned in ("", "-") else float(cleaned)


def aeso_rows(rows: list[dict], as_of: datetime) -> tuple[list[tuple], list[tuple]]:
    """Split AESO rows into (finished actuals, forecasts) up to the as-of time."""
    demand, forecast = [], []
    for row in rows:
        hour = datetime.fromisoformat(row["begin_datetime_utc"]).replace(tzinfo=UTC)
        actual = number(row.get("alberta_internal_load"))
        predicted = number(row.get("forecast_alberta_internal_load"))
        if actual is not None and hour + timedelta(hours=1) <= as_of:
            demand.append((hour, actual))
        if predicted is not None and hour <= as_of:
            forecast.append((hour, predicted))
    return demand, forecast


def scalar(url: str, sql: str, params: tuple) -> int:
    with connect(url) as conn:
        return conn.execute(sql, params).fetchone()[0]


def load_aeso(url: str, key: str, as_of: datetime) -> None:
    today = as_of.astimezone(ALBERTA).date()
    for start, end in blocks(DEMAND_START, today, 365):
        first = datetime.combine(start, datetime.min.time(), ALBERTA).astimezone(UTC)
        after = datetime.combine(end + timedelta(days=1), datetime.min.time(), ALBERTA)
        after = after.astimezone(UTC)
        expected = int((after - first).total_seconds() // 3600)
        have = scalar(
            url,
            "select count(*) from raw.demand where hour_start >= %s and hour_start < %s",
            (first, after),
        )
        if have == expected:
            print(f"  AESO {start} to {end}: already loaded")
            continue
        for attempt in range(3):
            try:
                rows = fetch_actual_forecast(key, start, end)
                break
            except SourceError:
                if attempt == 2:
                    raise
                time.sleep(20)
        demand, forecast = aeso_rows(rows, as_of)
        upsert(url, "raw.demand", ["hour_start"], ["load_mw"], demand)
        upsert(url, "raw.aeso_forecast", ["hour_start"], ["forecast_mw"], forecast)
        print(f"  AESO {start} to {end}: {len(demand)} actuals, {len(forecast)} forecasts")
        time.sleep(1)


def records(frame: pd.DataFrame, location: str, columns: list[str]) -> list[tuple]:
    return [
        (location, hour.to_pydatetime(), *(None if pd.isna(v) else float(v) for v in values))
        for hour, *values in frame[["hour_start", *columns]].itertuples(index=False)
    ]


def load_weather(url: str, as_of: datetime) -> None:
    keys = ["location", "hour_start"]
    for location, (lat, lon, _) in LOCATIONS.items():
        for start, end in blocks(WEATHER_START, as_of.date(), 183):
            first = datetime.combine(start, datetime.min.time(), UTC)
            last = min(datetime.combine(end, datetime.min.time(), UTC) + timedelta(hours=23), as_of)
            expected = int((last - first).total_seconds() // 3600) + 1
            complete = scalar(
                url,
                "select count(*) from raw.weather where location = %s "
                "and hour_start between %s and %s "
                "and ((temp_day1 is not null and temp_day2 is not null) "
                "or temp_stitched is not null)",
                (location, first, last),
            )
            if complete == expected:
                print(f"  weather {location} {start}: already loaded")
                continue
            frame = openmeteo.previous_runs(lat, lon, start, end)
            frame = frame[frame["hour_start"] <= as_of]
            upsert(url, "raw.weather", keys, ["temp_day1", "temp_day2"],
                   records(frame, location, ["temp_day1", "temp_day2"]))
            gaps = frame[frame["temp_day1"].isna() | frame["temp_day2"].isna()]["hour_start"]
            if len(gaps):
                fill = openmeteo.stitched(lat, lon, gaps.min().date(), gaps.max().date())
                fill = fill[fill["hour_start"].isin(gaps)]
                upsert(url, "raw.weather", keys, ["temp_stitched"],
                       records(fill, location, ["temp_stitched"]))
            print(f"  weather {location} {start} to {end}: {len(frame)} hours, "
                  f"{len(gaps)} needed filling")
            time.sleep(2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", help="load nothing after this time (Alberta time)")
    as_of = parse_as_of(parser.parse_args().as_of)
    settings = load_settings()
    try:
        create_tables(settings.database_url)
        print("Demand and AESO forecast")
        load_aeso(settings.database_url, settings.aeso_api_key, as_of)
        print("Weather")
        load_weather(settings.database_url, as_of)
    except SourceError as exc:
        print(f"FAILED: {exc}\nRun the command again to continue where it stopped.")
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
