# Frame Extractor

Simple desktop app for extracting image frames from a selected section of a video using FFmpeg.

## Features

- Select any local video file.
- Choose output root folder.
- Pick range with typed start/end fields and sliders.
- Extract all frames only within selected time range.
- Creates unique output folder per run to avoid overwrite.
- Shows extraction log and frame progress.

## Requirements

- Windows (tested target)
- Python 3.10+
- FFmpeg and ffprobe available:
  - Either in PATH, or
  - Placed at `bin/ffmpeg.exe` and `bin/ffprobe.exe` beside app files.

## Run from source

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Build .exe

```powershell
pyinstaller --noconfirm .\FrameExtractor.spec
```

Optional bundled ffmpeg layout in project root:

- `bin/ffmpeg.exe`
- `bin/ffprobe.exe`

Build output:

- `dist/FrameExtractor.exe`
