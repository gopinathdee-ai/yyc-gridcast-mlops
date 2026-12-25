"""The number to beat: demand in the same Alberta clock hour one week earlier."""

from datetime import datetime

import pandas as pd

from gridcast.access import available_demand
from gridcast.issue import target_hours
from gridcast.timeutil import same_hour_last_week


def baseline_forecast(demand: pd.DataFrame, issued: datetime) -> pd.DataFrame:
    """24 hourly values using only demand that had been published at `issued`."""
    known = available_demand(demand, issued).set_index("hour_start")["load_mw"]
    hours = target_hours(issued)
    return pd.DataFrame(
        {
            "issued": issued,
            "hour_start": pd.to_datetime(hours, utc=True),
            "lead": range(len(hours)),
            "forecast_mw": [known.get(same_hour_last_week(h), float("nan")) for h in hours],
        }
    )
