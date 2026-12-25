"""AESO's own forecast, for comparison only. Model and feature code must never import this."""

from datetime import datetime

import pandas as pd

from gridcast.access import Fetch

LABEL = "AESO (latest revision, probably favourable to AESO)"  # rule C2


def aeso_history(fetch: Fetch, start: datetime, end: datetime) -> pd.DataFrame:
    return fetch(
        "select hour_start, forecast_mw from raw.aeso_forecast "
        "where hour_start >= %s and hour_start < %s",
        (start, end),
    )
