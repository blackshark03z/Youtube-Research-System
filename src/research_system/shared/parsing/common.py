from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from ..time.utc import parse_utc


_DURATION = re.compile(r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$")
_LEGACY_DURATION = re.compile(r"P(?:(?P<days>\d+)D)?T?(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?")


def duration_to_seconds(value: str) -> int:
    match = _DURATION.fullmatch(value)
    if not match or not any(match.group(name) for name in ("days", "hours", "minutes", "seconds")):
        raise ValueError(f"invalid ISO-8601 duration: {value}")
    return int(match.group("days") or 0) * 86400 + int(match.group("hours") or 0) * 3600 + int(match.group("minutes") or 0) * 60 + int(match.group("seconds") or 0)


def format_duration(seconds: int) -> str:
    if seconds < 0:
        raise ValueError("duration cannot be negative")
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def legacy_duration_to_seconds(value: str) -> int:
    match = _LEGACY_DURATION.fullmatch(value or "")
    if not match:
        return 0
    parts = {name: int(number or 0) for name, number in match.groupdict().items()}
    return parts["days"] * 86400 + parts["hours"] * 3600 + parts["minutes"] * 60 + parts["seconds"]


def legacy_format_duration(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def parse_datetime(value: str) -> datetime:
    return parse_utc(value)


def safe_int(value: object, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        parsed = int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return default
    return parsed


def extract_video_id(value: str) -> str:
    raw = value.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{6,32}", raw):
        return raw
    parts = urlsplit(raw)
    if parts.netloc.lower() in {"youtu.be", "www.youtu.be"}:
        candidate = parts.path.strip("/").split("/")[0]
    elif parts.netloc.lower().endswith("youtube.com"):
        candidate = parse_qs(parts.query).get("v", [""])[0]
    else:
        candidate = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,32}", candidate):
        raise ValueError("could not extract a valid YouTube video ID")
    return candidate
