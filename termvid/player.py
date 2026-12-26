"""Terminal video playback loop: decode, pace, drop late frames, handle keys."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .render import RenderConfig, fit_grid, render_frame
from .terminal import KeyReader, Terminal
from .video import VideoError, VideoInfo, open_capture, probe_video

QUIT_KEYS = {"q", "Q", "\x1b"}
PAUSE_KEY = " "
KEY_POLL_INTERVAL = 0.01


@dataclass
class PlaybackStats:
    shown: int = 0
    dropped: int = 0
    elapsed: float = 0.0
    loops_completed: int = 0


def _format_fps(fps: float) -> str:
    return f"{fps:.2f}".rstrip("0").rstrip(".")


def _layout(
    info: VideoInfo,
    config: RenderConfig,
    term_cols: int,
    term_rows: int,
) -> tuple[int, int]:
    reserve = 1 if term_rows >= 4 else 0
    return fit_grid(
        info.width,
        info.height,
        term_cols,
        term_rows,
        requested_width=config.width,
        reserve_rows=reserve,
    )


def _read_until(
    cap: cv2.VideoCapture, next_index: int, target_index: int
) -> tuple[np.ndarray | None, int]:
    """Read sequentially until frame ``target_index`` (skipping earlier ones)."""
    frame: np.ndarray | None = None
    while next_index <= target_index:
        ok, frame = cap.read()
        if not ok or frame is None:
            return None, next_index
        next_index += 1
    return frame, next_index


def play_video(
    path: str | Path,
    config: RenderConfig,
    fps_cap: float = 24.0,
    loop: bool = False,
    max_frames: int | None = None,
) -> PlaybackStats:
    """Play a video inside the terminal using the alternate screen buffer.

    Frame timing is anchored to the first ready frame. If rendering falls more
    than 0.75 frame intervals behind, that frame is dropped (not displayed) so
    playback stays close to real time instead of slowing down.

    Keys: q/Q/Esc quit, Space pause/resume. Audio is never touched.
    """
    if fps_cap <= 0:
        raise ValueError("fps must be positive")
    if max_frames is not None and max_frames < 1:
        raise ValueError("max_frames must be at least 1")

    info = probe_video(path)
    target = str(Path(path).expanduser())
    source_fps = info.fps
    effective_fps = max(0.1, min(source_fps, float(fps_cap)))
    frame_interval = 1.0 / effective_fps
    step = source_fps / effective_fps
    drop_threshold = frame_interval * 0.75

    stats = PlaybackStats()
    wall_start = time.monotonic()

    terminal = Terminal()
    keys = KeyReader()
    with terminal, keys:
        term_cols, term_rows = terminal.size()
        cols, rows = _layout(info, config, term_cols, term_rows)

        paused = False
        paused_at = 0.0
        quit_requested = False
        start_time = 0.0
        last_rendered = ""
        pending_clear = True
        reached_limit = False

        def status_text() -> str:
            state = " PAUSED  |  " if paused else " "
            hints = "space resume  q quit" if paused else "space pause  q quit"
            return (
                f"{state}{hints}  |  {info.width}x{info.height} -> {cols}x{rows}"
                f"  |  {config.style}  |  {_format_fps(effective_fps)} fps"
            )

        def handle_keys() -> None:
            nonlocal paused, paused_at, start_time, quit_requested
            toggled = False
            for key in keys.read_keys():
                if key in QUIT_KEYS:
                    quit_requested = True
                elif key == PAUSE_KEY:
                    now = time.monotonic()
                    if paused:
                        paused = False
                        start_time += now - paused_at
                    else:
                        paused = True
                        paused_at = now
                    toggled = True
            if toggled and last_rendered and not pending_clear:
                terminal.draw(
                    last_rendered,
                    status_text(),
                    term_cols,
                    term_rows,
                    paused=paused,
                )

        def relayout_if_needed() -> None:
            nonlocal term_cols, term_rows, cols, rows, pending_clear
            size = terminal.size()
            if size != (term_cols, term_rows):
                term_cols, term_rows = size
                cols, rows = _layout(info, config, term_cols, term_rows)
                pending_clear = True

        while not quit_requested:
            cap = open_capture(target)
            next_src = 0
            k = 0
            anchored = False
            loop_frames = 0
            pending_clear = True

            try:
                while not quit_requested:
                    if max_frames is not None and k >= max_frames:
                        reached_limit = True
                        break

                    relayout_if_needed()
                    target_idx = int(k * step + 0.5)
                    frame, next_src = _read_until(cap, next_src, target_idx)
                    if frame is None:
                        break
                    loop_frames += 1
                    pts = target_idx / source_fps

                    if not anchored:
                        # Anchor the clock to the first frame that is actually
                        # ready, so slow codec startup never drops frame 0.
                        start_time = time.monotonic() - pts
                        anchored = True

                    while True:
                        handle_keys()
                        if quit_requested:
                            break
                        if paused:
                            time.sleep(KEY_POLL_INTERVAL)
                            continue
                        remaining = (start_time + pts) - time.monotonic()
                        if remaining <= 0:
                            break
                        time.sleep(min(KEY_POLL_INTERVAL, remaining))
                    if quit_requested:
                        break

                    now = time.monotonic()
                    if now - (start_time + pts) > drop_threshold:
                        stats.dropped += 1
                        k += 1
                        continue

                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    rendered = render_frame(rgb, config, cols, rows)
                    terminal.draw(
                        rendered,
                        status_text(),
                        term_cols,
                        term_rows,
                        paused=paused,
                        clear=pending_clear,
                    )
                    pending_clear = False
                    last_rendered = rendered
                    stats.shown += 1
                    k += 1

                    if max_frames is not None and k >= max_frames:
                        reached_limit = True
                        break
            finally:
                cap.release()

            if quit_requested or reached_limit:
                break
            if loop_frames == 0:
                if stats.shown == 0:
                    raise VideoError(f"could not decode any video frames: {target}")
                break
            stats.loops_completed += 1
            if not loop:
                break

    stats.elapsed = time.monotonic() - wall_start
    return stats
