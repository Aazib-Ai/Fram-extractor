from __future__ import annotations

from datetime import datetime
from pathlib import Path


def create_unique_output_dir(root_dir: Path, prefix: str) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = root_dir / f"{prefix}_{timestamp}"
    counter = 2

    while candidate.exists():
        candidate = root_dir / f"{prefix}_{timestamp}_{counter}"
        counter += 1

    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def count_generated_frames(output_dir: Path) -> int:
    return sum(1 for item in output_dir.iterdir() if item.is_file() and item.suffix.lower() == ".png")
