"""Answer the open questions about the AESO API: `python -m gridcast.probe_aeso`.

Prints counts and dates only. The one file it writes is under data/, which git ignores.
"""

import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from gridcast import ALBERTA
from gridcast.aeso import SourceError, fetch_actual_forecast
from gridcast.config import load_settings

SNAPSHOT = Path(__file__).resolve().parent.parent / "data" / "probe_aeso_forecast.json"
ACTUAL = "alberta_internal_load"
FORECAST = "forecast_alberta_internal_load"


def has_value(row: dict, column: str) -> bool:
    return str(row.get(column) or "").strip() not in ("", "-")


def summarize(rows: list[dict]) -> str:
    if not rows:
        return "0 rows"
    local = sorted(r["begin_datetime_mpt"] for r in rows)
    return (
        f"{len(rows)} rows, {local[0]} to {local[-1]} Alberta, "
        f"{sum(has_value(r, ACTUAL) for r in rows)} actuals, "
        f"{sum(has_value(r, FORECAST) for r in rows)} forecasts"
    )


def offsets(rows: list[dict]) -> list[float]:
    """Distinct values of (local time - UTC) in hours."""
    return sorted(
        {
            (
                datetime.fromisoformat(r["begin_datetime_mpt"])
                - datetime.fromisoformat(r["begin_datetime_utc"])
            ).total_seconds()
            / 3600
            for r in rows
        }
    )


def main() -> int:
    key = load_settings().aeso_api_key
    now = datetime.now(ALBERTA)
    today = now.date()

    def ask(label: str, start: date, end: date | None = None) -> list[dict]:
        time.sleep(1)  # AESO publishes no rate limit, so go gently
        try:
            rows = fetch_actual_forecast(key, start, end)
        except SourceError as exc:
            print(f"  {label}: {exc}")
            return []
        print(f"  {label}: {summarize(rows)}")
        return rows

    print(f"Run at {now:%Y-%m-%d %H:%M} Alberta time\n")
    print("1. Does the API return future hours?")
    today_rows = ask("today only", today)
    ask("today to today+2", today, today + timedelta(days=2))
    ask("tomorrow only", today + timedelta(days=1))

    print("\n2. How long a date range does one request allow?")
    for days in (31, 366, 732, 2100):
        ask(f"{days} days", today - timedelta(days=days), today - timedelta(days=1))

    print("\n3. How far back?")
    ask("2000-01-01", date(2000, 1, 1))

    print("\n4. Are the UTC and local fields consistent across clock changes?")
    for day in (date(2025, 3, 9), date(2025, 11, 2), date(2026, 3, 8), date(2026, 11, 1)):
        rows = ask(str(day), day)
        if rows:
            print(f"      local minus UTC: {offsets(rows)} hours")

    print("\n5. Has today's forecast been revised since the last probe?")
    current = {r["begin_datetime_utc"]: r[FORECAST] for r in today_rows if has_value(r, FORECAST)}
    if SNAPSHOT.exists():
        old = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        shared = old["values"].keys() & current.keys()
        changed = sum(old["values"][hour] != current[hour] for hour in shared)
        print(f"  compared with {old['at']}: {changed} of {len(shared)} shared hours changed")
    else:
        print("  no earlier probe saved; run again later to compare")
    if current:
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(
            json.dumps({"at": now.isoformat(timespec="minutes"), "values": current}),
            encoding="utf-8",
        )
    return 0 if today_rows else 1


if __name__ == "__main__":
    sys.exit(main())
