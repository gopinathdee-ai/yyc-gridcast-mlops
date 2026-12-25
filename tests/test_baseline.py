"""Sprint 3 tests: issue times, baseline, scoring, hold-out and snapshots."""

import subprocess
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pytest

from gridcast import access, baseline, snapshot
from gridcast.backtest import run_baseline
from gridcast.issue import issue_clock_times, issues, target_hours
from gridcast.scoring import add_slices, check_holdout, drop_holdout, metrics
from gridcast.timeutil import parse_as_of


def demand_series(start="2024-01-01 00:00", hours=24 * 30):
    first = parse_as_of(start)
    times = [first + timedelta(hours=i) for i in range(hours)]
    # Each value encodes its position, so we can tell which hour was used.
    return pd.DataFrame(
        {"hour_start": pd.to_datetime(times, utc=True), "load_mw": [float(i) for i in range(hours)]}
    )


def test_issue_times_setting():
    assert issue_clock_times({}) == [time(8)]
    assert issue_clock_times({"ISSUE_TIMES": "14:00, 02:00"}) == [time(2), time(14)]
    with pytest.raises(ValueError):
        issue_clock_times({"ISSUE_TIMES": "08:30"})


def test_issue_moments_follow_alberta_clock():
    moments = list(issues(date(2024, 3, 9), date(2024, 3, 11), [time(8)]))
    assert [m.hour for m in moments] == [15, 14, 14]  # clocks moved on 10 March 2024
    assert len(list(issues(date(2024, 3, 10), date(2024, 3, 10), [time(2)]))) == 0
    assert len(target_hours(moments[0])) == 24


def test_baseline_uses_the_value_one_week_earlier():
    demand = demand_series()
    out = baseline.baseline_forecast(demand, parse_as_of("2024-01-15 08:00"))
    position = demand.set_index("hour_start")["load_mw"]
    expected = position.loc[out["hour_start"] - pd.Timedelta(7, unit="D")]
    assert out["forecast_mw"].tolist() == expected.tolist()


def test_baseline_cannot_see_the_future():
    demand = demand_series()
    issued = parse_as_of("2024-01-15 08:00")
    changed = demand.copy()
    changed.loc[changed["hour_start"] >= pd.Timestamp(issued), "load_mw"] = -1.0
    pd.testing.assert_frame_equal(
        baseline.baseline_forecast(demand, issued), baseline.baseline_forecast(changed, issued)
    )


def test_backtest_only_scores_actuals_known_at_as_of():
    issued = parse_as_of("2024-01-15 08:00")
    scored = run_baseline(demand_series(), [issued], as_of=issued + timedelta(hours=5))
    assert scored["hour_start"].max() == issued + timedelta(hours=3)


def test_metrics():
    frame = pd.DataFrame({"forecast_mw": [110.0, 90.0, None], "load_mw": [100.0, 100.0, 100.0]})
    assert metrics(frame) == {"hours": 2, "mae": 10.0, "mape": 10.0, "bias": 0.0}


def test_slices_mark_holidays_in_alberta_time():
    times = [parse_as_of("2024-12-25 23:00"), parse_as_of("2024-12-28 12:00")]
    frame = pd.DataFrame({"hour_start": pd.to_datetime(times, utc=True), "lead": [0, 23]})
    out = add_slices(frame)
    assert out["day_type"].tolist() == ["holiday", "weekend"]
    assert out["season"].tolist() == ["winter", "winter"]
    assert out["hours_ahead"].tolist() == ["0-5", "18-23"]
    assert out["week"].tolist() == ["2024-12-23", "2024-12-23"]


def test_holdout_is_protected():
    check_holdout(date(2025, 12, 31), final_test=False)
    check_holdout(date(2026, 3, 1), final_test=True)
    with pytest.raises(ValueError):
        check_holdout(date(2026, 1, 1), final_test=False)


def test_late_2025_forecasts_do_not_score_2026_hours():
    times = [parse_as_of("2025-12-31 23:00"), parse_as_of("2026-01-01 00:00")]
    frame = pd.DataFrame({"hour_start": pd.to_datetime(times, utc=True)})
    assert len(drop_holdout(frame, final_test=False)) == 1
    assert len(drop_holdout(frame, final_test=True)) == 2


def test_model_side_code_never_touches_aeso_forecasts():
    for module in (access, baseline, snapshot):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "aeso_forecast" not in source and "benchmark" not in source


def test_snapshot_is_repeatable_and_stops_before_as_of(tmp_path):
    times = pd.to_datetime([datetime(2025, 12, 31, h, tzinfo=UTC) for h in (1, 2)], utc=True)
    weather = pd.DataFrame(
        {"location": "calgary", "hour_start": times, "temp_day1": 1.0, "temp_day2": 2.0,
         "temp_stitched": float("nan")}
    )
    asked = []

    def fetch(sql, params):
        asked.append(params)
        if "raw.demand" in sql:
            return pd.DataFrame({"hour_start": times, "load_mw": [1.0, 2.0]})
        return weather.iloc[::-1].copy()  # unsorted on purpose

    as_of = parse_as_of("2026-01-01 00:00")
    first = snapshot.write(snapshot.build(fetch, as_of), tmp_path / "a")
    second = snapshot.write(snapshot.build(fetch, as_of), tmp_path / "b")
    assert first == second
    assert all(as_of in params for params in asked)


def test_no_data_files_are_tracked_by_git():
    root = Path(__file__).resolve().parent.parent
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.split()
    assert not [f for f in tracked if f.endswith((".parquet", ".csv"))]
    assert {f for f in tracked if f.startswith("data/")} <= {"data/.gitignore", "data/training.dvc"}
    assert ".env" not in tracked and ".dvc/config.local" not in tracked
