"""Measure termvid rendering speed (and optionally video decode cost).

Examples:
    python scripts/benchmark.py
    python scripts/benchmark.py --cols 120 --frames 40
    python scripts/benchmark.py --video demo.mp4 --fps 24

This measures Python rendering and OpenCV decode. Terminal write throughput
depends on the terminal app, font, window size and is not included.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from termvid.render import STYLES, RenderConfig, char_grid_rows, render_frame
from termvid.video import open_capture


def make_test_frame(width: int, height: int) -> np.ndarray:
    """A colorful synthetic RGB frame with gradients and shapes."""
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    frame = np.empty((height, width, 3), dtype=np.float32)
    frame[..., 0] = 120 + 100 * np.sin(x / width * 5.0)
    frame[..., 1] = 70 + 120 * (y / height)
    frame[..., 2] = 90 + 120 * np.cos(x / width * 3.0 + y / height * 2.0)
    cv2.circle(
        frame,
        (width // 3, height // 2),
        max(5, height // 5),
        (250, 230, 120),
        -1,
        cv2.LINE_AA,
    )
    cv2.rectangle(
        frame,
        (width * 2 // 3, height // 4),
        (width * 5 // 6, height * 3 // 4),
        (30, 80, 220),
        -1,
    )
    np.clip(frame, 0, 255, out=frame)
    return frame.astype(np.uint8)


def decode_benchmark(video: Path, max_frames: int) -> tuple[float, int, int, int, np.ndarray]:
    cap = open_capture(video)
    ok, frame = cap.read()
    if not ok or frame is None:
        cap.release()
        raise RuntimeError(f"could not decode video: {video}")
    height, width = frame.shape[:2]
    first_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    times: list[float] = []
    count = 0
    started = time.perf_counter()
    try:
        while count < max_frames:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            count += 1
    finally:
        elapsed = time.perf_counter() - started
        cap.release()
    if count == 0:
        raise RuntimeError(f"could not decode video: {video}")
    return elapsed / count * 1000.0, count, width, height, first_rgb


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--video",
        type=Path,
        default=None,
        help="optional video to measure decode cost (frames are also taken from it)",
    )
    parser.add_argument("--cols", type=int, default=120, help="ASCII width (default: 120)")
    parser.add_argument("--frames", type=int, default=40, help="frames per style (default: 40)")
    parser.add_argument("--fps", type=float, default=24.0, help="target playback fps")
    parser.add_argument(
        "--styles",
        nargs="+",
        choices=STYLES,
        default=list(STYLES),
        help="styles to benchmark (default: all)",
    )
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    args = parser.parse_args()

    if args.frames < 3:
        parser.error("--frames must be at least 3")
    if args.cols < 10:
        parser.error("--cols must be at least 10")

    decode_ms = 0.0
    decode_frames = 0
    if args.video is not None:
        decode_ms, decode_frames, width, height, rgb_frame = decode_benchmark(
            args.video, args.frames
        )
        source = f"{args.video} ({width}x{height}, {decode_frames} frames measured)"
        print(f"Decode + BGR->RGB: {decode_ms:.2f} ms/frame")
    else:
        width, height = args.width, args.height
        rgb_frame = make_test_frame(width, height)
        source = f"synthetic {width}x{height} (decode not included)"
        print("Decode: not included (pass --video FILE to measure it)")

    rows = char_grid_rows(args.cols, width, height)
    print(
        f"Frame: {width}x{height} -> grid {args.cols}x{rows} | "
        f"target {args.fps:g} fps | {args.frames} frames/style"
    )
    print(f"Source: {source}")
    print()
    header = (
        f"{'style':<8} {'render':>10} {'max fps':>9} {'KB/frame':>9} "
        f"{'MB/s @fps':>10} {'with decode ms':>15}"
    )
    print(header)
    print("-" * len(header))

    for style in args.styles:
        config = RenderConfig(style=style, charset=" .:-=+*#%@")
        output_bytes = 0
        # Warm up (first call may include caches / lazy imports).
        for _ in range(2):
            output_bytes = len(render_frame(rgb_frame, config, args.cols, rows).encode("utf-8"))
        samples = 0
        started = time.perf_counter()
        while samples < args.frames:
            output_bytes = len(render_frame(rgb_frame, config, args.cols, rows).encode("utf-8"))
            samples += 1
        elapsed = time.perf_counter() - started
        render_ms = elapsed / samples * 1000.0
        max_fps = 1000.0 / render_ms if render_ms > 0 else float("inf")
        kb = output_bytes / 1024.0
        mb_per_s = kb * args.fps / 1024.0
        combined = render_ms + (decode_ms if args.video is not None else 0.0)
        print(
            f"{style:<8} {render_ms:>8.2f}ms {max_fps:>9.1f} {kb:>9.1f} "
            f"{mb_per_s:>10.2f} {combined:>13.2f}ms"
        )

    print()
    print("Note: 'max fps' is Python rendering only; terminal output and key polling")
    print("add overhead. If playback cannot keep up, lower --width or --fps.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
