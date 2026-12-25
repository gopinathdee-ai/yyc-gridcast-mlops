"""Forecast error, overall and in slices."""

from datetime import date

import holidays
import pandas as pd

from gridcast import ALBERTA

HOLDOUT_START = date(2026, 1, 1)  # rule M5: not used to choose anything
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}


def check_holdout(last: date, final_test: bool) -> None:
    if last >= HOLDOUT_START and not final_test:
        raise ValueError(
            f"{last} is in the 2026 hold-out. Use --final-test only when the design is frozen."
        )


def drop_holdout(scored: pd.DataFrame, final_test: bool) -> pd.DataFrame:
    """Remove hold-out hours, including those a late-2025 forecast reaches into."""
    if final_test:
        return scored
    first_held_out = pd.Timestamp(HOLDOUT_START, tz=ALBERTA)
    return scored[scored["hour_start"] < first_held_out]


def add_slices(scored: pd.DataFrame) -> pd.DataFrame:
    """Add the columns used to break errors down. Needs `hour_start` and `lead`."""
    local = scored["hour_start"].dt.tz_convert(ALBERTA)
    out = scored.copy()
    out["season"] = local.dt.month.map(SEASONS)
    out["hours_ahead"] = pd.cut(out["lead"], [-1, 5, 11, 17, 23],
                                labels=["0-5", "6-11", "12-17", "18-23"])
    days = holidays.Canada(subdiv="AB", years=sorted(set(local.dt.year)))
    out["day_type"] = "weekday"
    out.loc[local.dt.dayofweek >= 5, "day_type"] = "weekend"
    out.loc[local.dt.date.map(lambda d: d in days), "day_type"] = "holiday"
    wall_day = local.dt.tz_localize(None).dt.normalize()
    monday = wall_day - pd.to_timedelta(local.dt.dayofweek, unit="D")
    out["week"] = monday.dt.strftime("%Y-%m-%d")
    return out


def metrics(scored: pd.DataFrame) -> dict:
    """MAE and bias in MW, MAPE in percent. Rows without both values are left out."""
    rows = scored.dropna(subset=["forecast_mw", "load_mw"])
    error = rows["forecast_mw"] - rows["load_mw"]
    return {
        "hours": len(rows),
        "mae": float(error.abs().mean()),
        "mape": float((error.abs() / rows["load_mw"]).mean() * 100),
        "bias": float(error.mean()),
    }


def table(scored: pd.DataFrame, by: str) -> pd.DataFrame:
    groups = scored.groupby(by, observed=True)
    return pd.DataFrame({name: metrics(group) for name, group in groups}).T
