"""GridCast: next-24-hour Alberta electricity demand forecasting."""

import zoneinfo

# Use only the pinned `tzdata` package, never the operating system's time zone files,
# so Windows, GitHub Actions and Vercel convert Alberta time the same way.
zoneinfo.reset_tzpath([])
zoneinfo.ZoneInfo.clear_cache()

ALBERTA = zoneinfo.ZoneInfo("America/Edmonton")
