"""Data quality report: `python -m gridcast.quality [--as-of ...]`. Counts and dates only."""

import argparse
import sys
from datetime import datetime, timedelta

import pandas as pd

from gridcast import ALBERTA
from gridcast.access import database_fetch
from gridcast.aeso import SourceError
from gridcast.config import load_settings
from gridcast.locations import LOCATIONS
from gridcast.timeutil import parse_as_of

LOAD_RANGE = (6000, 15000)  # MW; anything outside is suspicious
TEMP_RANGE = (-60, 45)  # degrees C


def missing_ranges(hours: pd.Series) -> list[tuple[pd.Timestamp, pd.Timestamp, int]]:
    """Gaps between the first and last stored hour, as (first missing, last missing, count)."""
    if hours.empty:
        return []
    ordered = hours.sort_values().reset_index(drop=True)
    step = ordered.diff()
    one = timedelta(hours=1)
    return [
        (ordered[i - 1] + one, ordered[i] - one, int(step[i] / one) - 1)
        for i in ordered.index[step > one]
    ]


def describe(name: str, frame: pd.DataFrame, column: str, limits: tuple) -> int:
    if frame.empty:
        print(f"{name}: NO DATA")
        return 1
    gaps = missing_ranges(frame["hour_start"])
    values = frame[column].dropna()
    odd = int((~values.between(*limits)).sum())
    first, last = (t.tz_convert(ALBERTA) for t in (frame["hour_start"].min(),
                                                   frame["hour_start"].max()))
    print(f"{name}: {len(frame)} hours, {first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M}, "
          f"{sum(g[2] for g in gaps)} missing, {odd} outside {limits}")
    for start, end, count in gaps[:5]:
        print(f"    gap: {start.tz_convert(ALBERTA):%Y-%m-%d %H:%M} to "
              f"{end.tz_convert(ALBERTA):%Y-%m-%d %H:%M} ({count} h)")
    return int(bool(gaps) or odd > 0)


def report(fetch, as_of: datetime) -> int:
    problems = describe(
        "Demand", fetch("select hour_start, load_mw from raw.demand where hour_start <= %s",
                        (as_of,)), "load_mw", LOAD_RANGE)
    problems += describe(
        "AESO forecast (benchmark only)",
        fetch("select hour_start, forecast_mw from raw.aeso_forecast where hour_start <= %s",
              (as_of,)), "forecast_mw", LOAD_RANGE)
    weather = fetch(
        "select location, hour_start, temp_day1, temp_day2, temp_stitched from raw.weather "
        "where hour_start <= %s", (as_of,))
    for location in LOCATIONS:
        rows = weather[weather["location"] == location]
        best = rows["temp_day1"].fillna(rows["temp_day2"]).fillna(rows["temp_stitched"])
        problems += describe(f"Weather {location}", rows.assign(temperature=best),
                             "temperature", TEMP_RANGE)
        no_day = rows["temp_day1"].isna() | rows["temp_day2"].isna()
        unfilled = int((no_day & best.isna()).sum())
        stitched = int((no_day & rows["temp_stitched"].notna()).sum())
        print(f"    lacking a day-ahead value: {int(no_day.sum())} h, "
              f"stitched: {stitched} h, with no value at all: {unfilled} h")
        problems += int(unfilled > 0)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", help="check data up to this time (Alberta time)")
    as_of = parse_as_of(parser.parse_args().as_of)
    try:
        problems = report(database_fetch(load_settings().database_url), as_of)
    except SourceError as exc:
        print(f"FAILED: {exc}")
        return 1
    print("No problems found." if not problems else "Some series have problems (see above).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
