"""Sprint 1 tests. No network, no secrets, made-up data only."""

from datetime import date, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import httpx
import lightgbm as lgb
import numpy as np
import pytest
from fastapi.testclient import TestClient

from gridcast import ALBERTA, aeso, check, probe_aeso
from gridcast.config import Settings, load_settings

ROOT = Path(__file__).resolve().parent.parent
SECRET = "not-a-real-key-123"


def test_settings_read_env_file_and_environment_wins(tmp_path):
    env = tmp_path / ".env"
    env.write_text("AESO_API_KEY=from-file\nDATABASE_URL=postgresql://file\n", encoding="utf-8")
    settings = load_settings(env, environ={"AESO_API_KEY": "from-environment"})
    assert settings.aeso_api_key == "from-environment"
    assert settings.database_url == "postgresql://file"


def test_printing_settings_shows_no_secret():
    assert SECRET not in repr(Settings(aeso_api_key=SECRET, database_url=SECRET))


def test_missing_key_gives_clear_failure(capsys):
    assert check.run(Settings(), {"AESO": check.check_aeso}) == 1
    assert "AESO_API_KEY is empty" in capsys.readouterr().out


def test_unexpected_errors_do_not_print_their_message(capsys):
    def explode(settings):
        raise RuntimeError(f"connection string was {SECRET}")

    assert check.run(Settings(), {"Neon": explode}) == 1
    assert SECRET not in capsys.readouterr().out


def test_bad_connection_string_is_not_echoed():
    with pytest.raises(aeso.SourceError) as error:
        check.check_neon(Settings(database_url=f"psql '{SECRET}'"))
    assert SECRET not in str(error.value)


@pytest.mark.parametrize(
    "payload",
    [
        {"return": {"Actual Forecast Report": [{"a": 1}]}},
        {"Actual Forecast Report": [{"a": 1}]},
        {"return": [{"a": 1}]},
    ],
)
def test_aeso_rows_are_found_in_known_response_shapes(payload):
    assert aeso.find_rows(payload) == [{"a": 1}]


def test_aeso_sends_key_in_header_not_in_url():
    def handler(request):
        assert request.headers["API-KEY"] == SECRET
        assert SECRET not in str(request.url)
        return httpx.Response(200, json={"return": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert aeso.fetch_actual_forecast(SECRET, date(2026, 1, 1), client=client) == []


def test_probe_measures_utc_offset():
    rows = [{"begin_datetime_utc": "2026-01-01 07:00", "begin_datetime_mpt": "2026-01-01 00:00"}]
    assert probe_aeso.offsets(rows) == [-7.0]


@pytest.mark.parametrize(
    ("day", "hours"),
    [((2025, 1, 15), -7), ((2025, 7, 15), -6), ((2026, 12, 15), -6), ((2027, 1, 15), -6)],
)
def test_alberta_offset(day, hours):
    offset = datetime(*day, 12, tzinfo=ALBERTA).utcoffset()
    assert offset.total_seconds() / 3600 == hours


def test_api_health():
    spec = spec_from_file_location("api_app", ROOT / "api" / "app.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert TestClient(module.app).get("/health").json() == {"ok": True}


def test_hosted_api_does_not_depend_on_lightgbm():
    """Vercel lacks libgomp.so.1, so adding LightGBM there would break the API."""
    assert "lightgbm" not in pins(ROOT / "api" / "requirements.txt")
    assert "import lightgbm" not in (ROOT / "api" / "app.py").read_text(encoding="utf-8")


def test_lightgbm_trains_where_forecasts_are_made():
    x = np.arange(200, dtype=float).reshape(-1, 1)
    data = lgb.Dataset(x, 2 * x[:, 0])
    model = lgb.train({"objective": "regression", "verbose": -1}, data, 20)
    assert model.predict(np.array([[150.0]]))[0] > model.predict(np.array([[50.0]]))[0]


def pins(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split(";")[0].split("==") for line in lines if "==" in line)


def test_api_versions_match_the_main_requirements():
    main, api = pins(ROOT / "requirements.txt"), pins(ROOT / "api" / "requirements.txt")
    assert api and all(main[name] == version for name, version in api.items())
