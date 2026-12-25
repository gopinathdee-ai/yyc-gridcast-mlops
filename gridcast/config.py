"""Settings come from .env locally and from environment variables when hosted."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


@dataclass(frozen=True)
class Settings:
    # repr=False keeps secrets out of printed objects and error reports.
    aeso_api_key: str = field(default="", repr=False)
    database_url: str = field(default="", repr=False)


def load_settings(
    env_file: Path | None = ENV_FILE, environ: Mapping[str, str] | None = None
) -> Settings:
    """Read settings. A real environment variable wins over the .env file."""
    environ = os.environ if environ is None else environ
    values: dict[str, str | None] = {}
    if env_file is not None and env_file.exists():
        values.update(dotenv_values(env_file, encoding="utf-8-sig"))

    def get(name: str) -> str:
        return (environ.get(name) or values.get(name) or "").strip()

    return Settings(aeso_api_key=get("AESO_API_KEY"), database_url=get("DATABASE_URL"))
