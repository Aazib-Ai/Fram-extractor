from __future__ import annotations

from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from queue import Empty, Queue

from config import (
    APP_TITLE,
    DEFAULT_INITIAL_CLIP_SECONDS,
    FRAME_FILE_PATTERN,
    LOG_POLL_INTERVAL_MS,
    OUTPUT_PREFIX,
    SUPPORTED_VIDEO_EXTENSIONS,
    WINDOW_SIZE,
)
from ffmpeg_runner import build_extract_command, resolve_ffmpeg_path, run_extract_process
from media_probe import get_video_duration_seconds, resolve_ffprobe_path
from output_manager import count_generated_frames, create_unique_output_dir
from validators import (
    ensure_writable_directory,
    format_seconds_for_ui,
    parse_time_to_seconds,
    validate_time_range,
)


class FrameExtractorApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry(WINDOW_SIZE)
        self.minsize(840, 540)

        self.ffmpeg_path: str | None = None
        self.ffprobe_path: str | None = None
        self.video_duration = 0.0
        self.video_path = tk.StringVar()
        self.output_root = tk.StringVar()
        self.start_time = tk.StringVar(value="00:00:00")
        self.end_time = tk.StringVar(value="00:00:00")
        self.status_text = tk.StringVar(value="Pick a video to start.")
        self.frame_text = tk.StringVar(value="Frames: 0")

        self._is_syncing = False
        self._worker: threading.Thread | None = None
        self._events: Queue[tuple[str, object]] = Queue()

        self._build_ui()
        self._wire_events()
        self._detect_ffmpeg_tools()

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=14)
        container.pack(fill=tk.BOTH, expand=True)

        row_video = ttk.Frame(container)
        row_video.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row_video, text="Video file").pack(anchor=tk.W)
        entry_video = ttk.Entry(row_video, textvariable=self.video_path)
        entry_video.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        ttk.Button(row_video, text="Browse", command=self._pick_video).pack(side=tk.LEFT)

        row_out = ttk.Frame(container)
        row_out.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(row_out, text="Output folder").pack(anchor=tk.W)
        entry_out = ttk.Entry(row_out, textvariable=self.output_root)
        entry_out.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        ttk.Button(row_out, text="Browse", command=self._pick_output).pack(side=tk.LEFT)

        time_box = ttk.LabelFrame(container, text="Range")
        time_box.pack(fill=tk.X, pady=(0, 10))

        typed_row = ttk.Frame(time_box)
        typed_row.pack(fill=tk.X, padx=10, pady=(8, 4))
        ttk.Label(typed_row, text="Start (SS/MM:SS/HH:MM:SS)").pack(side=tk.LEFT)
        ttk.Entry(typed_row, width=16, textvariable=self.start_time).pack(side=tk.LEFT, padx=(8, 18))
        ttk.Label(typed_row, text="End").pack(side=tk.LEFT)
        ttk.Entry(typed_row, width=16, textvariable=self.end_time).pack(side=tk.LEFT, padx=(8, 0))

        slider_row = ttk.Frame(time_box)
        slider_row.pack(fill=tk.X, padx=10, pady=(4, 10))
        ttk.Label(slider_row, text="Start").grid(row=0, column=0, sticky=tk.W)
        self.start_scale = tk.Scale(
            slider_row,
            from_=0,
            to=1,
            orient=tk.HORIZONTAL,
            resolution=1,
            showvalue=False,
            command=self._on_start_slider,
        )
        self.start_scale.grid(row=0, column=1, sticky=tk.EW, padx=(10, 0))

        ttk.Label(slider_row, text="End").grid(row=1, column=0, sticky=tk.W)
        self.end_scale = tk.Scale(
            slider_row,
            from_=0,
            to=1,
            orient=tk.HORIZONTAL,
            resolution=1,
            showvalue=False,
            command=self._on_end_slider,
        )
        self.end_scale.grid(row=1, column=1, sticky=tk.EW, padx=(10, 0))
        slider_row.columnconfigure(1, weight=1)

        action_row = ttk.Frame(container)
        action_row.pack(fill=tk.X, pady=(0, 8))
        self.extract_button = ttk.Button(action_row, text="Start Extraction", command=self._start_extraction)
        self.extract_button.pack(side=tk.LEFT)
        self.progress = ttk.Progressbar(action_row, mode="indeterminate")
        self.progress.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(12, 0))

        info_row = ttk.Frame(container)
        info_row.pack(fill=tk.X)
        ttk.Label(info_row, textvariable=self.status_text).pack(side=tk.LEFT, anchor=tk.W)
        ttk.Label(info_row, textvariable=self.frame_text).pack(side=tk.RIGHT, anchor=tk.E)

        log_box = ttk.LabelFrame(container, text="Extraction log")
        log_box.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        self.log_text = tk.Text(log_box, height=10, wrap="word")
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        self.log_text.configure(state=tk.DISABLED)

    def _wire_events(self) -> None:
        self.start_time.trace_add("write", lambda *_: self._on_typed_time_change())
        self.end_time.trace_add("write", lambda *_: self._on_typed_time_change())

    def _detect_ffmpeg_tools(self) -> None:
        try:
            self.ffmpeg_path = resolve_ffmpeg_path()
            self.ffprobe_path = resolve_ffprobe_path(self.ffmpeg_path)
            self.status_text.set("FFmpeg detected. Select a video.")
        except FileNotFoundError as exc:
            self.ffmpeg_path = None
            self.ffprobe_path = None
            self.status_text.set(str(exc))
            messagebox.showwarning(APP_TITLE, f"FFmpeg tools not found.\\n\\n{exc}")

    def _pick_video(self) -> None:
        selected = filedialog.askopenfilename(
            title="Select video",
            filetypes=[("Video files", " ".join(SUPPORTED_VIDEO_EXTENSIONS)), ("All files", "*.*")],
        )
        if not selected:
            return

        self.video_path.set(selected)
        self._load_video_metadata(Path(selected))

    def _pick_output(self) -> None:
        selected = filedialog.askdirectory(title="Select output folder")
        if selected:
            self.output_root.set(selected)
            self._validate_form()

    def _load_video_metadata(self, video_file: Path) -> None:
        if not self.ffprobe_path:
            self.status_text.set("ffprobe is not available.")
            return

        try:
            self.video_duration = get_video_duration_seconds(video_file, self.ffprobe_path)
        except RuntimeError as exc:
            messagebox.showerror(APP_TITLE, str(exc))
            self.status_text.set("Could not read video duration.")
            return

        max_seconds = max(1, int(self.video_duration))
        self.start_scale.configure(to=max_seconds)
        self.end_scale.configure(to=max_seconds)

        default_end = min(self.video_duration, DEFAULT_INITIAL_CLIP_SECONDS)
        self._is_syncing = True
        self.start_scale.set(0)
        self.end_scale.set(default_end)
        self.start_time.set(format_seconds_for_ui(0))
        self.end_time.set(format_seconds_for_ui(default_end))
        self._is_syncing = False

        self.status_text.set(f"Loaded video. Duration: {format_seconds_for_ui(self.video_duration)}")
        self._validate_form()

    def _on_start_slider(self, value: str) -> None:
        if self._is_syncing:
            return
        start_value = float(value)
        end_value = float(self.end_scale.get())
        if start_value >= end_value:
            end_value = min(self.video_duration, start_value + 1)
            self.end_scale.set(end_value)
        self._is_syncing = True
        self.start_time.set(format_seconds_for_ui(start_value))
        self.end_time.set(format_seconds_for_ui(end_value))
        self._is_syncing = False
        self._validate_form()

    def _on_end_slider(self, value: str) -> None:
        if self._is_syncing:
            return
        end_value = float(value)
        start_value = float(self.start_scale.get())
        if end_value <= start_value:
            start_value = max(0, end_value - 1)
            self.start_scale.set(start_value)
        self._is_syncing = True
        self.start_time.set(format_seconds_for_ui(start_value))
        self.end_time.set(format_seconds_for_ui(end_value))
        self._is_syncing = False
        self._validate_form()

    def _on_typed_time_change(self) -> None:
        if self._is_syncing or self.video_duration <= 0:
            return
        try:
            start_seconds = parse_time_to_seconds(self.start_time.get())
            end_seconds = parse_time_to_seconds(self.end_time.get())
        except ValueError:
            self._validate_form()
            return

        self._is_syncing = True
        self.start_scale.set(max(0, min(self.video_duration, start_seconds)))
        self.end_scale.set(max(0, min(self.video_duration, end_seconds)))
        self._is_syncing = False
        self._validate_form()

    def _validate_form(self) -> bool:
        if not self.ffmpeg_path or not self.ffprobe_path:
            self.extract_button.state(["disabled"])
            return False

        video = Path(self.video_path.get().strip())
        if not video.exists() or not video.is_file():
            self.status_text.set("Select a valid video file.")
            self.extract_button.state(["disabled"])
            return False

        output_root = Path(self.output_root.get().strip()) if self.output_root.get().strip() else None
        if not output_root:
            self.status_text.set("Select an output folder.")
            self.extract_button.state(["disabled"])
            return False

        writable_error = ensure_writable_directory(output_root)
        if writable_error:
            self.status_text.set(writable_error)
            self.extract_button.state(["disabled"])
            return False

        try:
            start_seconds = parse_time_to_seconds(self.start_time.get())
            end_seconds = parse_time_to_seconds(self.end_time.get())
        except ValueError as exc:
            self.status_text.set(str(exc))
            self.extract_button.state(["disabled"])
            return False

        range_error = validate_time_range(start_seconds, end_seconds, self.video_duration)
        if range_error:
            self.status_text.set(range_error)
            self.extract_button.state(["disabled"])
            return False

        clip_len = end_seconds - start_seconds
        self.status_text.set(f"Ready. Clip length: {clip_len:.2f}s")
        self.extract_button.state(["!disabled"])
        return True

    def _start_extraction(self) -> None:
        if self._worker and self._worker.is_alive():
            return

        if not self._validate_form():
            return

        assert self.ffmpeg_path is not None
        video = Path(self.video_path.get().strip())
        output_root = Path(self.output_root.get().strip())
        start_seconds = parse_time_to_seconds(self.start_time.get())
        end_seconds = parse_time_to_seconds(self.end_time.get())

        run_output_dir = create_unique_output_dir(output_root, OUTPUT_PREFIX)
        output_pattern = run_output_dir / FRAME_FILE_PATTERN
        command = build_extract_command(
            ffmpeg_path=self.ffmpeg_path,
            input_video=video,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            output_pattern=output_pattern,
        )

        self._clear_log()
        self.frame_text.set("Frames: 0")
        self.status_text.set("Extracting frames...")
        self.extract_button.state(["disabled"])
        self.progress.start(12)

        self._worker = threading.Thread(
            target=self._run_worker,
            args=(command, run_output_dir),
            daemon=True,
        )
        self._worker.start()
        self.after(LOG_POLL_INTERVAL_MS, self._poll_events)

    def _run_worker(self, command: list[str], run_output_dir: Path) -> None:
        def on_log(line: str) -> None:
            self._events.put(("log", line))

        def on_frame(frame_number: int | None) -> None:
            if frame_number is not None:
                self._events.put(("frame", frame_number))

        return_code, frame_count = run_extract_process(command, on_log=on_log, on_frame=on_frame)
        generated = count_generated_frames(run_output_dir)
        self._events.put(("done", (return_code, frame_count, generated, str(run_output_dir))))

    def _poll_events(self) -> None:
        has_pending = False
        while True:
            try:
                event_type, payload = self._events.get_nowait()
            except Empty:
                break

            has_pending = True
            if event_type == "log":
                self._append_log(str(payload))
            elif event_type == "frame":
                self.frame_text.set(f"Frames: {int(payload)}")
            elif event_type == "done":
                self._finish_extraction(payload)

        if self._worker and self._worker.is_alive():
            self.after(LOG_POLL_INTERVAL_MS, self._poll_events)
        elif has_pending:
            self.after(20, self._poll_events)

    def _finish_extraction(self, payload: object) -> None:
        return_code, _, generated, output_dir = payload  # type: ignore[misc]
        self.progress.stop()

        if return_code == 0:
            self.status_text.set(f"Done. Extracted {generated} frame(s).")
            messagebox.showinfo(APP_TITLE, f"Extraction complete.\\n\\nOutput: {output_dir}\\nFrames: {generated}")
        else:
            self.status_text.set("Extraction failed. Check log.")
            messagebox.showerror(APP_TITLE, "Extraction failed. Review the log output for details.")

        self.extract_button.state(["!disabled"])

    def _append_log(self, line: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, line + "\\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _clear_log(self) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)
