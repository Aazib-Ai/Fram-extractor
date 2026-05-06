from __future__ import annotations

from pathlib import Path
import shutil
import subprocess


def resolve_ffprobe_path(ffmpeg_path: str | None) -> str:
    if ffmpeg_path:
        ffmpeg_file = Path(ffmpeg_path)
        candidates = [
            ffmpeg_file.with_name("ffprobe.exe"),
            ffmpeg_file.with_name("ffprobe"),
            ffmpeg_file.parent / "ffprobe.exe",
            ffmpeg_file.parent / "ffprobe",
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)

    ffprobe_path = shutil.which("ffprobe")
    if ffprobe_path:
        return ffprobe_path

    raise FileNotFoundError("ffprobe was not found. Install FFmpeg or place ffprobe.exe beside ffmpeg.exe.")


def get_video_duration_seconds(video_path: Path, ffprobe_path: str) -> float:
    command = [
        ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "Unknown ffprobe failure."
        raise RuntimeError(f"Failed to read video duration: {detail}")

    try:
        duration = float(completed.stdout.strip())
    except ValueError as exc:
        raise RuntimeError("ffprobe returned an invalid duration value.") from exc

    if duration <= 0:
        raise RuntimeError("Video duration must be greater than zero.")

    return duration
