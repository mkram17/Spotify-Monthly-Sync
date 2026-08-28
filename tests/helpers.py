"""Shared test helpers."""

from datetime import datetime

from spotify_common import LOCAL_TZ


def frozen_datetime(moment):
    """Return a datetime subclass whose now() always reports `moment`.

    Subclassing keeps fromisoformat() and friends intact, so patching a
    module's `datetime` name with this only affects the clock.
    """

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz) if tz else moment.replace(tzinfo=None)

    return _Frozen


def at(text):
    """Parse an ISO timestamp into the project's local timezone."""
    return datetime.fromisoformat(text).astimezone(LOCAL_TZ)
