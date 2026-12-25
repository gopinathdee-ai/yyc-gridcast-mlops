"""The only way pipeline steps read source data: everything is filtered by an as-of time.

AESO's forecast is deliberately not available here (rule F5).
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pandas as pd

from gridcast.db import connect

DEMAND_PUBLISH_LAG = timedelta(hours=1)  # after the hour ends
WEATHER_PUBLISH_DELAY = timedelta(hours=6)  # after the forecast model run starts

Fetch = Callable[[str, tuple], pd.DataFrame]


def available_demand(frame: pd.DataFrame, as_of: datetime) -> pd.DataFrame:
    """Keep only hours whose actual demand had been published at `as_of`."""
    published = frame["hour_start"] + timedelta(hours=1) + DEMAND_PUBLISH_LAG
    return frame[published <= as_of].reset_index(drop=True)


def available_weather(frame: pd.DataFrame, as_of: datetime) -> pd.DataFrame:
    """For each hour, pick the freshest temperature forecast published by `as_of`.

    A day-N value was predicted N*24 hours before its hour. Hours further ahead than
    the 2-day forecast could reach are dropped. `offset_days` 0 marks a stitched value.
    """
    day1_known = frame["hour_start"] - timedelta(hours=24) + WEATHER_PUBLISH_DELAY <= as_of
    day2_known = frame["hour_start"] - timedelta(hours=48) + WEATHER_PUBLISH_DELAY <= as_of
    use1 = day1_known & frame["temp_day1"].notna()
    use2 = ~use1 & day2_known & frame["temp_day2"].notna()
    use0 = ~use1 & ~use2 & day2_known & frame["temp_stitched"].notna()

    out = frame[["location", "hour_start"]].copy()
    out["temperature_c"] = (
        frame["temp_day1"].where(use1)
        .fillna(frame["temp_day2"].where(use2))
        .fillna(frame["temp_stitched"].where(use0))
    )
    out["offset_days"] = use1.astype(int) + 2 * use2.astype(int)
    return out[use1 | use2 | use0].reset_index(drop=True)


def database_fetch(url: str) -> Fetch:
    def fetch(sql: str, params: tuple) -> pd.DataFrame:
        with connect(url) as conn:
            cur = conn.execute(sql, params)
            frame = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
        frame["hour_start"] = pd.to_datetime(frame["hour_start"], utc=True)
        for column in frame.columns.difference(["hour_start", "location"]):
            frame[column] = pd.to_numeric(frame[column])
        return frame

    return fetch


class DataAccess:
    """Source data as it was known at one moment."""

    def __init__(self, fetch: Fetch, as_of: datetime):
        if as_of.tzinfo is None:
            raise ValueError("as_of needs a time zone")
        self.as_of = as_of.astimezone(UTC)
        self._fetch = fetch

    def demand(self, start: datetime) -> pd.DataFrame:
        rows = self._fetch(
            "select hour_start, load_mw from raw.demand "
            "where hour_start >= %s and hour_start <= %s order by hour_start",
            (start, self.as_of),
        )
        return available_demand(rows, self.as_of)

    def weather(self, start: datetime, end: datetime) -> pd.DataFrame:
        rows = self._fetch(
            "select location, hour_start, temp_day1, temp_day2, temp_stitched from raw.weather "
            "where hour_start >= %s and hour_start < %s order by location, hour_start",
            (start, end),
        )
        return available_weather(rows, self.as_of)
