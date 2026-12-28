"""Turn messy drone and survey timestamps into UTC when the source allows it."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


GPS_EPOCH = datetime(1980, 1, 6, tzinfo=timezone.utc)
# GPS time is ahead of UTC by the leap-second count. As of 2017 that count is 18.
# The engine records this assumption whenever it converts GPS seconds.
GPS_UTC_LEAP_SECONDS = 18


def parse_timestamp(value: Any, assume_utc_if_naive: bool = False) -> tuple[str | None, str | None, str | None]:
    """Return (raw, utc_iso, note).

    If the source has no timezone, UTC is left empty unless the caller says the
    clock is already UTC. Guessing Pacific time would hide a one-hour error.
    """
    if value is None or value == "":
        return None, None, "No timestamp was found."
    raw = str(value).strip()
    text = raw.replace("Z", "+00:00")
    for fmt in (
        None,
        "%Y:%m:%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y:%m:%d %H:%M:%S%z",
    ):
        try:
            if fmt is None:
                dt = datetime.fromisoformat(text)
            else:
                dt = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if dt.tzinfo is None:
            if assume_utc_if_naive:
                dt = dt.replace(tzinfo=timezone.utc)
                return raw, dt.isoformat(), "Timestamp had no zone; treated as UTC because the file said so."
            return raw, None, "Timestamp has no time zone. It was not converted to UTC."
        return raw, dt.astimezone(timezone.utc).isoformat(), "Converted to UTC from the tagged time zone."
    return raw, None, "Timestamp could not be parsed."


def gps_seconds_to_utc(gps_seconds: float) -> str:
    utc = GPS_EPOCH + timedelta(seconds=float(gps_seconds) - GPS_UTC_LEAP_SECONDS)
    return utc.isoformat()
