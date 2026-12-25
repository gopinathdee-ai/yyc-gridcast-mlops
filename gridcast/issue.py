"""When forecasts are made (rule F2), and which hours each one covers."""

import os
from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, time, timedelta

from gridcast import ALBERTA

HORIZON_HOURS = 24
DEFAULT_ISSUE_TIMES = "08:00"


def issue_clock_times(environ: Mapping[str, str] | None = None) -> list[time]:
    """Alberta clock times from the ISSUE_TIMES setting, e.g. "08:00" or "02:00,14:00"."""
    environ = os.environ if environ is None else environ
    text = environ.get("ISSUE_TIMES") or DEFAULT_ISSUE_TIMES
    times = sorted({time.fromisoformat(part.strip()) for part in text.split(",")})
    if any(t.minute or t.second for t in times):
        raise ValueError("ISSUE_TIMES must be on the hour")
    return times


def issues(first: date, last: date, times: list[time]) -> Iterator[datetime]:
    """Every issue moment in UTC from `first` to `last` (Alberta dates, both included)."""
    day = first
    while day <= last:
        for clock in times:
            wall = datetime.combine(day, clock)
            moment = wall.replace(tzinfo=ALBERTA).astimezone(UTC)
            if moment.astimezone(ALBERTA).replace(tzinfo=None) == wall:  # skipped by DST
                yield moment
        day += timedelta(days=1)


def target_hours(issued: datetime) -> list[datetime]:
    return [issued + timedelta(hours=step) for step in range(HORIZON_HOURS)]
