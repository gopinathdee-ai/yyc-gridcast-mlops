"""Write the training data to files for DVC to version: `python -m gridcast.snapshot`.

The same as-of time gives byte-identical files. AESO's forecast is not included (rule F5).
"""

import argparse
import hashlib
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from gridcast.access import DataAccess, database_fetch
from gridcast.aeso import SourceError
from gridcast.config import load_settings
from gridcast.timeutil import parse_as_of

FOLDER = Path(__file__).resolve().parent.parent / "data" / "training"
DEFAULT_AS_OF = "2026-01-01 00:00"  # stops before the hold-out
DEMAND_FROM = datetime(2020, 1, 1, tzinfo=UTC)
WEATHER_FROM = datetime(2021, 3, 24, tzinfo=UTC)


def build(fetch, as_of: datetime) -> dict[str, pd.DataFrame]:
    demand = DataAccess(fetch, as_of).demand(DEMAND_FROM)
    # Raw columns, so training can apply the as-of choice for each issue time itself.
    weather = fetch(
        "select location, hour_start, temp_day1, temp_day2, temp_stitched from raw.weather "
        "where hour_start >= %s and hour_start < %s",
        (WEATHER_FROM, as_of),
    )
    weather = weather.sort_values(["location", "hour_start"]).reset_index(drop=True)
    return {"demand": demand, "weather": weather}


def write(frames: dict[str, pd.DataFrame], folder: Path) -> dict[str, str]:
    folder.mkdir(parents=True, exist_ok=True)
    fingerprints = {}
    for name, frame in frames.items():
        path = folder / f"{name}.parquet"
        frame.to_parquet(path, index=False)
        fingerprints[name] = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return fingerprints


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", default=DEFAULT_AS_OF, help="Alberta time")
    as_of = parse_as_of(parser.parse_args().as_of)
    if as_of > parse_as_of(DEFAULT_AS_OF):
        print("Note: this snapshot includes hold-out data (2026). Do not tune on it.")
    try:
        frames = build(database_fetch(load_settings().database_url), as_of)
    except SourceError as exc:
        print(f"FAILED: {exc}")
        return 1
    for name, fingerprint in write(frames, FOLDER).items():
        print(f"{name:<8} {len(frames[name]):>8,} rows   fingerprint {fingerprint}")
    print(f"Written to {FOLDER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
