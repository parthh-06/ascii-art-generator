"""Video/image decoding helpers built on OpenCV."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np


class VideoError(RuntimeError):
    """A media file is missing, unreadable or has unusable properties."""


@dataclass(frozen=True)
class VideoInfo:
    path: str
    width: int
    height: int
    fps: float
    frame_count: int

    @property
    def duration(self) -> float:
        """Duration in seconds, or 0.0 when the frame count is unknown."""
        if self.frame_count > 0 and self.fps > 0:
            return self.frame_count / self.fps
        return 0.0


def _check_file(path: str | Path) -> Path:
    p = Path(path).expanduser()
    if not p.exists():
        raise VideoError(f"file not found: {p}")
    if not p.is_file():
        raise VideoError(f"not a file: {p}")
    return p


def open_capture(path: str | Path) -> cv2.VideoCapture:
    """Open a video file or raise VideoError with a readable message."""
    p = _check_file(path)
    cap = cv2.VideoCapture(str(p))
    if not cap.isOpened():
        cap.release()
        raise VideoError(f"could not open video: {p}")
    return cap


def probe_video(path: str | Path) -> VideoInfo:
    """Read basic properties without decoding the whole file."""
    p = _check_file(path)
    cap = open_capture(p)
    try:
        raw_fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(raw_fps) or raw_fps <= 0 or raw_fps > 240:
            fps = 30.0
        else:
            fps = float(raw_fps)

        raw_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if math.isfinite(raw_count) and raw_count > 0:
            frame_count = int(round(raw_count))
        else:
            frame_count = 0

        width = int(round(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0))
        height = int(round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0))

        if width <= 0 or height <= 0:
            # Some containers only reveal dimensions after the first decode.
            ok, frame = cap.read()
            if not ok or frame is None or frame.size == 0:
                raise VideoError(f"could not decode any video frames: {p}")
            height, width = frame.shape[:2]
            if frame_count == 0:
                frame_count = 1
    finally:
        cap.release()

    if width <= 0 or height <= 0:
        raise VideoError(f"invalid video dimensions ({width}x{height}): {p}")
    return VideoInfo(
        path=str(p), width=width, height=height, fps=fps, frame_count=frame_count
    )


def iter_video_frames_rgb(
    path: str | Path, max_frames: int | None = None
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield ``(index, RGB frame)`` for consecutive decoded frames."""
    cap = open_capture(path)
    index = 0
    try:
        while max_frames is None or index < max_frames:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            yield index, cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            index += 1
    finally:
        cap.release()


def read_image_rgb(path: str | Path) -> np.ndarray:
    """Read an image (PNG/JPG/WebP/BMP/...) as an RGB array."""
    p = _check_file(path)
    image = cv2.imread(str(p), cv2.IMREAD_COLOR)
    if image is None:
        raise VideoError(f"could not read image: {p}")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
