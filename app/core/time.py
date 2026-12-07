"""Local "now" for comparing against stored assessment dates.

start_date/due_date are entered on the teacher's form as naive local wall-clock
time and stored in naive DateTime columns. Comparing them against
datetime.utcnow() reads them in the wrong frame: on a UTC container an IST date
is 5h30m ahead, so an assessment scheduled for tomorrow can compare as already
past and render as "Overdue 1 Day".
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import settings


def local_now() -> datetime:
    """Naive current time in APP_TIMEZONE — the same frame stored dates use."""
    return datetime.now(ZoneInfo(settings.APP_TIMEZONE)).replace(tzinfo=None)


def local_today():
    """Today's date in APP_TIMEZONE."""
    return local_now().date()
