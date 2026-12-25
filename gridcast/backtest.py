"""Score the baseline over past issue times: `python -m gridcast.backtest`.

By default it covers 2024 and 2025. 2026 is held out (rule M5).
"""

import argparse
import sys
from datetime import date, datetime, timedelta

import pandas as pd

from gridcast import ALBERTA
from gridcast.access import DataAccess, database_fetch
from gridcast.aeso import SourceError
from gridcast.baseline import baseline_forecast
from gridcast.benchmark import LABEL, aeso_history
from gridcast.config import load_settings
from gridcast.issue import issue_clock_times, issues
from gridcast.scoring import add_slices, check_holdout, drop_holdout, metrics, table
from gridcast.timeutil import parse_as_of


def run_baseline(demand: pd.DataFrame, moments: list[datetime], as_of: datetime) -> pd.DataFrame:
    """Forecast at every issue time, then attach the actuals known at `as_of`."""
    forecasts = []
    for issued in moments:
        # Nine days is enough history for "same hour last week", and keeps this fast.
        recent = demand[demand["hour_start"].between(issued - timedelta(days=9), issued)]
        forecasts.append(baseline_forecast(recent, issued))
    actual = demand[demand["hour_start"] + timedelta(hours=2) <= as_of]
    return pd.concat(forecasts).merge(actual, on="hour_start", how="inner")


def line(name: str, m: dict) -> str:
    return (f"  {name:<52} MAE {m['mae']:6.1f} MW   MAPE {m['mape']:5.2f} %   "
            f"bias {m['bias']:+6.1f} MW   ({m['hours']:,} hours)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2024-01-01", type=date.fromisoformat)
    parser.add_argument("--end", default="2025-12-31", type=date.fromisoformat)
    parser.add_argument("--as-of", help="use only actuals published by this time")
    parser.add_argument("--final-test", action="store_true", help="allow scoring 2026")
    args = parser.parse_args()
    try:
        check_holdout(args.end, args.final_test)
        as_of = parse_as_of(args.as_of)
        fetch = database_fetch(load_settings().database_url)
        first = datetime.combine(args.start, datetime.min.time(), ALBERTA)
        demand = DataAccess(fetch, as_of).demand(first - timedelta(days=9))
        times = issue_clock_times()
        moments = [m for m in issues(args.start, args.end, times) if m <= as_of]
        if not moments or demand.empty:
            print("Nothing to score in that range.")
            return 1
        scored = run_baseline(demand, moments, as_of)
        scored = add_slices(drop_holdout(scored, args.final_test))
        aeso = aeso_history(fetch, moments[0], moments[-1] + timedelta(hours=24))
    except (SourceError, ValueError) as exc:
        print(f"FAILED: {exc}")
        return 1

    both = scored.merge(aeso.rename(columns={"forecast_mw": "aeso_mw"}), on="hour_start")
    both = both.dropna(subset=["forecast_mw", "aeso_mw"])
    print(f"Backtest {args.start} to {args.end}, issued at "
          f"{', '.join(f'{t:%H:%M}' for t in times)} Alberta, 24 hours each")
    print(f"{len(moments):,} forecasts\n")
    print("Overall, on the same hours:")
    print(line("Baseline: same hour last week  <- the number to beat", metrics(both)))
    print(line(LABEL, metrics(both.assign(forecast_mw=both["aeso_mw"]))))

    for title, column in (("hours ahead", "hours_ahead"), ("season", "season"),
                          ("type of day", "day_type")):
        print(f"\nBaseline by {title}:")
        for name, row in table(scored, column).iterrows():
            print(line(str(name), row.to_dict() | {"hours": int(row["hours"])}))

    print("\nBaseline's five worst weeks (Monday date):")
    weeks = table(scored, "week").sort_values("mae", ascending=False).head(5)
    for name, row in weeks.iterrows():
        print(line(name, row.to_dict() | {"hours": int(row["hours"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
