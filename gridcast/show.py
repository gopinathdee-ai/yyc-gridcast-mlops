"""What was known at a moment: `python -m gridcast.show --as-of "2024-01-12 08:00"`."""

import argparse
import sys
from datetime import datetime, timedelta

from gridcast import ALBERTA
from gridcast.access import DataAccess, database_fetch
from gridcast.aeso import SourceError
from gridcast.config import load_settings
from gridcast.locations import LOCATIONS
from gridcast.timeutil import parse_as_of, same_hour_last_week


def local(moment: datetime) -> str:
    return f"{moment.astimezone(ALBERTA):%a %Y-%m-%d %H:%M}"


def show(data: DataAccess) -> None:
    as_of = data.as_of
    print(f"As of {local(as_of)} Alberta time\n")

    demand = data.demand(as_of - timedelta(days=9))
    print("Latest actual demand that had been published (hour starting):")
    for row in demand.tail(4).itertuples():
        print(f"  {local(row.hour_start)}  {row.load_mw:,.0f} MW")

    start = as_of.replace(minute=0, second=0, microsecond=0)
    if start < as_of:
        start += timedelta(hours=1)
    weather = data.weather(start, start + timedelta(hours=24))
    weather["weight"] = weather["location"].map(lambda name: LOCATIONS[name][2])
    weather["weighted"] = weather["temperature_c"] * weather["weight"]
    by_hour = weather.groupby("hour_start")[["weighted", "weight"]].sum()
    offsets = weather.groupby("hour_start")["offset_days"].agg(set)
    known = dict(zip(demand["hour_start"], demand["load_mw"], strict=True))
    source = {1: "1 day ahead", 2: "2 days ahead", 0: "stitched"}

    print("\nThe 24 hours to forecast:")
    print("  hour                  temperature  forecast used  same hour last week")
    for step in range(24):
        hour = start + timedelta(hours=step)
        temperature, used = "   none", "-"
        if hour in by_hour.index:
            row = by_hour.loc[hour]
            temperature = f"{row['weighted'] / row['weight']:5.1f} C"
            used = ", ".join(source[o] for o in sorted(offsets.loc[hour]))
        baseline = known.get(same_hour_last_week(hour))
        baseline_text = "none" if baseline is None else f"{baseline:,.0f} MW"
        print(f"  {local(hour)}  {temperature:>11}  {used:<13}  {baseline_text}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", required=True, help="Alberta time, e.g. '2024-01-12 08:00'")
    as_of = parse_as_of(parser.parse_args().as_of)
    try:
        show(DataAccess(database_fetch(load_settings().database_url), as_of))
    except SourceError as exc:
        print(f"FAILED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
