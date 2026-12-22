"""All times come from the server clock in Philippine time, never from a
tablet or PC clock (this replaces the old date/time breach check)."""
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import settings


def now_local() -> datetime:
    """Current time in the configured zone, without tzinfo (MariaDB DATETIME)."""
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None, microsecond=0)
