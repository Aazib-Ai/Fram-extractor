from __future__ import annotations

from pathlib import Path


def parse_time_to_seconds(value: str) -> float:
    raw = value.strip()
    if not raw:
        raise ValueError("Time value cannot be empty.")

    parts = raw.split(":")
    if len(parts) == 1:
        seconds = float(parts[0])
    elif len(parts) == 2:
        minutes = int(parts[0])
        seconds_part = float(parts[1])
        if seconds_part >= 60:
            raise ValueError("Seconds must be less than 60.")
        seconds = (minutes * 60) + seconds_part
    elif len(parts) == 3:
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds_part = float(parts[2])
        if minutes >= 60 or seconds_part >= 60:
            raise ValueError("Minutes and seconds must be less than 60.")
        seconds = (hours * 3600) + (minutes * 60) + seconds_part
    else:
        raise ValueError("Time format must be SS, MM:SS, or HH:MM:SS.")

    if seconds < 0:
        raise ValueError("Time cannot be negative.")

    return seconds


def format_seconds_for_ui(seconds: float) -> str:
    whole = int(max(0, round(seconds)))
    hours = whole // 3600
    minutes = (whole % 3600) // 60
    secs = whole % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_seconds_for_ffmpeg(seconds: float) -> str:
    safe_seconds = max(0.0, seconds)
    whole = int(safe_seconds)
    milliseconds = int(round((safe_seconds - whole) * 1000))

    if milliseconds == 1000:
        whole += 1
        milliseconds = 0

    hours = whole // 3600
    minutes = (whole % 3600) // 60
    secs = whole % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{milliseconds:03d}"


def validate_time_range(start_seconds: float, end_seconds: float, duration_seconds: float) -> str | None:
    if duration_seconds <= 0:
        return "Video duration could not be determined."
    if start_seconds < 0 or end_seconds < 0:
        return "Start and end time must be non-negative."
    if start_seconds >= end_seconds:
        return "Start time must be earlier than end time."
    if end_seconds > duration_seconds:
        return "End time cannot be greater than video duration."
    return None


def ensure_writable_directory(path: Path) -> str | None:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return f"Cannot create output folder: {exc}"

    if not path.is_dir():
        return "Output path is not a folder."

    probe_file = path / ".write_probe.tmp"
    try:
        probe_file.write_text("ok", encoding="utf-8")
        probe_file.unlink(missing_ok=True)
    except OSError as exc:
        return f"Output folder is not writable: {exc}"

    return None
