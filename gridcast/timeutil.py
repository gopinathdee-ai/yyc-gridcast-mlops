"""Time rules. Everything is stored in UTC; Alberta time is only for people and calendars."""

from datetime import UTC, datetime, timedelta

from gridcast import ALBERTA


def parse_as_of(text: str | None) -> datetime:
    """Read an --as-of value. Without an offset it means Alberta time. Returns UTC."""
    if text is None:
        return datetime.now(UTC)
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        local = moment.replace(tzinfo=ALBERTA)  # a repeated hour means its first occurrence
        if local.astimezone(UTC).astimezone(ALBERTA).replace(tzinfo=None) != moment:
            raise ValueError(f"{text} did not exist in Alberta (clocks skipped it)")
        moment = local
    return moment.astimezone(UTC)


def same_hour_last_week(hour_start: datetime) -> datetime:
    """The baseline's source hour: the same Alberta clock hour 7 days earlier (rule T6)."""
    wall = hour_start.astimezone(ALBERTA).replace(tzinfo=None) - timedelta(days=7)
    earlier = wall.replace(tzinfo=ALBERTA).astimezone(UTC)
    if earlier.astimezone(ALBERTA).replace(tzinfo=None) != wall:  # that hour did not exist
        return hour_start.astimezone(UTC) - timedelta(hours=168)
    return earlier
