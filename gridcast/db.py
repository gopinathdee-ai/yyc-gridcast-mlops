"""Database tables and writes. Source data lives in the `raw` schema."""

import psycopg

from gridcast.aeso import SourceError

SCHEMA = """
create schema if not exists raw;

create table if not exists raw.demand (
    hour_start timestamptz primary key,
    load_mw real not null,
    fetched_at timestamptz not null default now()
);

-- A benchmark only. Model code must never read this table (rule F5).
create table if not exists raw.aeso_forecast (
    hour_start timestamptz primary key,
    forecast_mw real not null,
    fetched_at timestamptz not null default now()
);

create table if not exists raw.weather (
    location text not null,
    hour_start timestamptz not null,
    temp_day1 real,      -- predicted 24 hours before the hour
    temp_day2 real,      -- predicted 48 hours before the hour
    temp_stitched real,  -- short-range stand-in, only where the two above are missing
    fetched_at timestamptz not null default now(),
    primary key (location, hour_start)
);
"""


def connect(url: str) -> psycopg.Connection:
    if not url:
        raise SourceError("DATABASE_URL is empty in .env")
    if not url.startswith(("postgresql://", "postgres://")):
        raise SourceError("DATABASE_URL must start with postgresql:// (no 'psql' or quotes)")
    try:
        return psycopg.connect(url, connect_timeout=30)
    except psycopg.Error as exc:
        # The driver's message can include the host and user name, so only classify it.
        text = str(exc).lower()
        reasons = {
            "password authentication": "wrong user name or password",
            "translate host name": "host name not found",
            "resolve host": "host name not found",
            "timeout": "timed out",
        }
        reason = next((r for needle, r in reasons.items() if needle in text), type(exc).__name__)
        raise SourceError(f"could not connect: {reason}") from None


def create_tables(url: str) -> None:
    with connect(url) as conn:
        conn.execute(SCHEMA)


def upsert(url: str, table: str, keys: list[str], values: list[str], rows: list[tuple]) -> int:
    """Insert rows, or update the given value columns where the key already exists.

    `table`, `keys` and `values` are fixed names from this code, never user input.
    A new connection is used each time because Neon closes idle ones.
    """
    if not rows:
        return 0
    columns = ", ".join(keys + values)
    updates = ", ".join(f"{c} = excluded.{c}" for c in values)
    with connect(url) as conn, conn.cursor() as cur:
        cur.execute(
            f"create temp table incoming on commit drop as select {columns} from {table} limit 0"
        )
        with cur.copy(f"copy incoming ({columns}) from stdin") as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute(
            f"insert into {table} ({columns}) select {columns} from incoming "
            f"on conflict ({', '.join(keys)}) do update set {updates}, fetched_at = now()"
        )
    return len(rows)
