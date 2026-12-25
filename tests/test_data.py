"""Sprint 2 tests: as-of rules, time changes and loading. No network or database."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from gridcast import access, backfill, quality
from gridcast.access import DataAccess, available_demand, available_weather
from gridcast.timeutil import parse_as_of, same_hour_last_week

AS_OF = datetime(2024, 1, 12, 15, tzinfo=UTC)


def hours(first: datetime, count: int) -> list[datetime]:
    return [first + timedelta(hours=i) for i in range(count)]


def demand_frame():
    times = hours(AS_OF - timedelta(hours=10), 20)  # includes 10 hours of "future"
    return pd.DataFrame({"hour_start": pd.to_datetime(times, utc=True), "load_mw": 10000.0})


def weather_frame(day1=1.0, day2=2.0, stitched=None, first=AS_OF, count=60):
    return pd.DataFrame(
        {
            "location": "calgary",
            "hour_start": pd.to_datetime(hours(first, count), utc=True),
            "temp_day1": pd.Series([day1] * count, dtype=float),
            "temp_day2": pd.Series([day2] * count, dtype=float),
            "temp_stitched": pd.Series([stitched] * count, dtype=float),
        }
    )


def test_demand_needs_the_hour_to_end_and_be_published():
    latest = available_demand(demand_frame(), AS_OF)["hour_start"].max()
    assert latest == AS_OF - timedelta(hours=2)  # 1 h long + 1 h publication lag


def test_weather_uses_freshest_published_forecast():
    out = available_weather(weather_frame(), AS_OF).set_index("hour_start")
    ahead = lambda h: AS_OF + timedelta(hours=h)  # noqa: E731
    assert out.loc[ahead(18), "offset_days"] == 1  # day-1 value was published just in time
    assert out.loc[ahead(19), "offset_days"] == 2  # not yet: fall back to day 2
    assert out.index.max() == ahead(42)  # nothing further ahead was published


def test_stitched_values_only_fill_gaps_and_are_marked():
    out = available_weather(weather_frame(day1=None, day2=None, stitched=3.0), AS_OF)
    assert set(out["offset_days"]) == {0} and set(out["temperature_c"]) == {3.0}
    assert out["hour_start"].max() == AS_OF + timedelta(hours=42)
    assert set(available_weather(weather_frame(stitched=3.0), AS_OF)["offset_days"]) == {1, 2}


def test_access_layer_filters_even_if_the_query_returns_everything():
    """A leak guard: whatever the database returns, later data is not passed on."""
    frames = {"raw.demand": demand_frame(), "raw.weather": weather_frame()}

    def careless_fetch(sql, params):
        return next(frame for table, frame in frames.items() if table in sql).copy()

    data = DataAccess(careless_fetch, AS_OF)
    assert data.demand(AS_OF - timedelta(days=1))["hour_start"].max() < AS_OF
    weather = data.weather(AS_OF, AS_OF + timedelta(days=3))
    lead = weather["hour_start"] - pd.Timestamp(AS_OF)
    made_before = lead - pd.to_timedelta(weather["offset_days"] * 24, unit="h")
    assert (made_before <= -access.WEATHER_PUBLISH_DELAY).all()


def test_access_layer_never_reads_the_aeso_forecast():
    assert "aeso_forecast" not in Path(access.__file__).read_text(encoding="utf-8")


def test_as_of_needs_a_time_zone():
    with pytest.raises(ValueError):
        DataAccess(lambda sql, params: None, datetime(2024, 1, 1))


@pytest.mark.parametrize(
    ("text", "utc"),
    [
        ("2024-01-12 08:00", datetime(2024, 1, 12, 15, tzinfo=UTC)),  # winter, UTC-7
        ("2024-07-12 08:00", datetime(2024, 7, 12, 14, tzinfo=UTC)),  # summer, UTC-6
        ("2027-01-12 08:00", datetime(2027, 1, 12, 14, tzinfo=UTC)),  # no more winter change
        ("2025-11-02 01:00", datetime(2025, 11, 2, 7, tzinfo=UTC)),  # repeated hour: first
        ("2024-01-12T15:00Z", AS_OF),
    ],
)
def test_parse_as_of(text, utc):
    assert parse_as_of(text) == utc


def test_parse_as_of_rejects_a_skipped_hour():
    with pytest.raises(ValueError):
        parse_as_of("2025-03-09 02:00")


def test_baseline_keeps_the_clock_hour_across_a_time_change():
    after_spring = parse_as_of("2025-03-12 08:00")
    assert same_hour_last_week(after_spring) == parse_as_of("2025-03-05 08:00")
    assert after_spring - same_hour_last_week(after_spring) == timedelta(hours=167)


def test_baseline_when_the_hour_did_not_exist():
    moment = parse_as_of("2025-03-16 02:00")
    assert moment - same_hour_last_week(moment) == timedelta(hours=168)


def test_blocks_cover_every_day_once():
    pieces = list(backfill.blocks(date(2020, 1, 1), date(2022, 3, 1), 365))
    days = [a + timedelta(days=i) for a, b in pieces for i in range((b - a).days + 1)]
    assert days == [date(2020, 1, 1) + timedelta(days=i) for i in range(len(days))]
    assert days[-1] == date(2022, 3, 1) and max((b - a).days for a, b in pieces) == 364


def test_aeso_rows_stop_at_the_as_of_time():
    rows = [
        {"begin_datetime_utc": f"2024-01-12 {hour}:00", "alberta_internal_load": actual,
         "forecast_alberta_internal_load": "10,100"}
        for hour, actual in (("13", "10,000"), ("15", ""), ("16", ""))
    ]
    demand, forecast = backfill.aeso_rows(rows, AS_OF)
    assert [value for _, value in demand] == [10000.0]
    assert [hour.hour for hour, _ in forecast] == [13, 15]


def test_quality_finds_gaps():
    series = pd.Series(pd.to_datetime([AS_OF, AS_OF + timedelta(hours=4)], utc=True))
    assert quality.missing_ranges(series)[0][2] == 3
