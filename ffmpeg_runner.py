from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable

from validators import format_seconds_for_ffmpeg

FrameCallback = Callable[[int | None], None]
LogCallback = Callable[[str], None]

_FRAME_RE = re.compile(r"frame=\s*(\d+)")


def resolve_ffmpeg_path() -> str:
    candidates = [
        Path(__file__).resolve().parent / "bin" / "ffmpeg.exe",
        Path(__file__).resolve().parent / "ffmpeg.exe",
        Path(__file__).resolve().parent / "bin" / "ffmpeg",
        Path(__file__).resolve().parent / "ffmpeg",
    ]

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        return ffmpeg_path

    raise FileNotFoundError(
        "ffmpeg was not found. Install FFmpeg or place ffmpeg.exe in a local bin folder."
    )


def build_extract_command(
    ffmpeg_path: str,
    input_video: Path,
    start_seconds: float,
    end_seconds: float,
    output_pattern: Path,
) -> list[str]:
    return [
        ffmpeg_path,
        "-hide_banner",
        "-loglevel",
        "info",
        "-i",
        str(input_video),
        "-ss",
        format_seconds_for_ffmpeg(start_seconds),
        "-to",
        format_seconds_for_ffmpeg(end_seconds),
        "-vsync",
        "vfr",
        str(output_pattern),
    ]


def run_extract_process(
    command: list[str],
    on_log: LogCallback | None = None,
    on_frame: FrameCallback | None = None,
) -> tuple[int, int]:
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        universal_newlines=True,
    )

    frame_count = 0
    assert process.stdout is not None

    for line in process.stdout:
        message = line.rstrip()
        if on_log:
            on_log(message)

        match = _FRAME_RE.search(message)
        if match:
            frame_count = int(match.group(1))
            if on_frame:
                on_frame(frame_count)

    return_code = process.wait()
    return return_code, frame_count
