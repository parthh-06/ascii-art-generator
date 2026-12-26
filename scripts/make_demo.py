"""Generate a small silent demo clip (sunset, boat, birds) for testing termvid.

Usage:
    python scripts/make_demo.py
    python scripts/make_demo.py --out demo.mp4 --seconds 6 --fps 24
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import cv2
import numpy as np


def _mix(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    return a + (b - a) * t


def _draw_frame(
    i: int,
    total: int,
    fps: float,
    width: int,
    height: int,
    horizon: int,
    sun_radius: int,
    grids: tuple[np.ndarray, ...],
    stars: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray],
) -> np.ndarray:
    sky_x, sky_y, water_x, water_y = grids
    star_x, star_y, star_color, star_phase = stars
    p = i / max(1, total - 1)
    t = i / fps

    frame = np.empty((height, width, 3), dtype=np.float32)

    # --- sky: day blue fading to a warm sunset -----------------------------
    sky_t = np.linspace(0.0, 1.0, horizon, dtype=np.float32)[:, None]
    top = _mix(np.array([20, 35, 90], np.float32), np.array([30, 22, 70], np.float32), p)
    horizon_col = _mix(
        np.array([75, 130, 205], np.float32),
        np.array([255, 140, 45], np.float32),
        p,
    )
    frame[:horizon] = top + (horizon_col - top) * (sky_t**1.4)[..., None]

    # Twinkling stars (fade out as the sky gets brighter / warmer).
    twinkle = 0.5 + 0.5 * np.sin(t * 2.6 + star_phase)
    star_alpha = (0.9 - 0.45 * p) * (0.35 + 0.65 * twinkle)
    for k in range(len(star_x)):
        y, x = int(star_y[k]), int(star_x[k])
        frame[y, x] += star_color[k] * float(star_alpha[k])

    # --- sun: glow + anti-aliased disk --------------------------------------
    sun_x = width * (0.40 + 0.14 * math.sin(t * 0.65))
    sun_y = height * (0.24 + 0.22 * p)
    dist = np.sqrt((sky_x - sun_x) ** 2 + (sky_y - sun_y) ** 2)
    sun_col = _mix(
        np.array([255, 232, 150], np.float32),
        np.array([255, 175, 70], np.float32),
        p,
    )
    glow = np.exp(-((dist / (sun_radius * 2.3)) ** 2)) * (0.30 + 0.25 * p)
    sky = frame[:horizon]
    sky += glow[..., None] * sun_col

    disk = np.clip((sun_radius - dist) / 1.8 + 0.5, 0.0, 1.0)[..., None]
    disk_col = _mix(
        np.array([255, 246, 214], np.float32),
        np.array([255, 224, 150], np.float32),
        p,
    )
    sky[:] = sky * (1.0 - disk) + disk_col * disk

    # --- water: gradient + sun reflection + wave highlights -----------------
    water = frame[horizon:]
    depth = (water_y - horizon).astype(np.float32)
    max_depth = float(max(1, height - horizon))
    water_t = (depth / max_depth)[..., None]
    w_top = _mix(
        np.array([45, 85, 150], np.float32),
        np.array([170, 95, 60], np.float32),
        p,
    )
    w_bottom = np.array([4, 14, 34], np.float32)
    water[:] = w_top + (w_bottom - w_top) * water_t

    drift = np.sin(depth * 0.25 + t * 3.0) * sun_radius * 0.18
    column = sun_radius * (0.35 + 0.75 * (depth / max_depth)) + 5.0
    reflection = np.exp(-(((water_x - sun_x - drift) / column) ** 2))
    reflection *= np.exp(-(depth / (max_depth * 0.62)))
    flicker = 0.62 + 0.38 * np.sin(depth * 0.52 + t * 4.4 + water_x * 0.045)
    water += (reflection * flicker)[..., None] * sun_col * 0.95

    wave = (
        np.sin(
            depth * 0.36
            - t * 2.6
            + np.sin(water_x * 0.032 + t * 0.8) * 2.1
        )
        > 0.80
    ).astype(np.float32)
    wave *= 0.22 + 0.55 * (depth / max_depth)
    wave_col = _mix(
        np.array([60, 90, 120], np.float32),
        np.array([110, 95, 85], np.float32),
        p,
    )
    water += wave[..., None] * wave_col

    np.clip(frame, 0.0, 255.0, out=frame)
    image = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_RGB2BGR)

    # --- sailboat silhouette crossing the horizon ---------------------------
    s = height / 360.0
    boat_x = width * (0.17 + 0.65 * p)
    boat_y = horizon + 8 * s + math.sin(t * 2.1) * 4 * s
    hull = np.array(
        [
            [boat_x - 65 * s, boat_y],
            [boat_x + 65 * s, boat_y],
            [boat_x + 45 * s, boat_y + 20 * s],
            [boat_x - 45 * s, boat_y + 20 * s],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(image, [hull], (10, 9, 12))
    mast_top = int(boat_y - 108 * s)
    cv2.line(
        image,
        (int(boat_x), int(boat_y)),
        (int(boat_x), mast_top),
        (12, 11, 15),
        max(2, int(3 * s)),
        cv2.LINE_AA,
    )
    sail = np.array(
        [
            [boat_x + 5 * s, mast_top],
            [boat_x + 5 * s, boat_y - 10 * s],
            [boat_x + 64 * s, boat_y - 10 * s],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(image, [sail], (238, 232, 218))
    sail_left = np.array(
        [
            [boat_x - 5 * s, mast_top + 22 * s],
            [boat_x - 5 * s, boat_y - 10 * s],
            [boat_x - 46 * s, boat_y - 10 * s],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(image, [sail_left], (182, 176, 170))

    # --- two seagulls --------------------------------------------------------
    for b in range(2):
        bird_x = (width * (0.12 + 0.2 * b) + t * (38 + 16 * b)) % (width + 60) - 30
        bird_y = height * (0.17 + 0.07 * b) + math.sin(t * 1.7 + b * 1.3) * 8 * s
        span = (11 + 2 * b) * s
        flap = math.sin(t * 5.0 + b) * 3 * s
        color = (40, 38, 45)
        thickness = max(1, int(2 * s))
        cv2.line(
            image,
            (int(bird_x - span), int(bird_y - span * 0.35 + flap)),
            (int(bird_x), int(bird_y)),
            color,
            thickness,
            cv2.LINE_AA,
        )
        cv2.line(
            image,
            (int(bird_x), int(bird_y)),
            (int(bird_x + span), int(bird_y - span * 0.35 + flap)),
            color,
            thickness,
            cv2.LINE_AA,
        )

    return image


def make_demo(
    out: Path,
    seconds: float = 6.0,
    fps: float = 24.0,
    width: int = 640,
    height: int = 360,
) -> int:
    out = Path(out)
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
    total = max(1, int(round(seconds * fps)))
    writer = cv2.VideoWriter(
        str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        writer.release()
        raise RuntimeError(f"could not open video writer for {out}")

    horizon = int(height * 0.62)
    sun_radius = max(10, int(height * 0.11))
    sky_y, sky_x = np.mgrid[0:horizon, 0:width].astype(np.float32)
    water_y, water_x = np.mgrid[horizon:height, 0:width].astype(np.float32)
    grids = (sky_x, sky_y, water_x, water_y)

    rng = np.random.default_rng(7)
    star_count = 46
    star_x = rng.integers(0, width, star_count)
    star_y = rng.integers(0, max(2, int(horizon * 0.72)), star_count)
    star_color = np.stack(
        [
            rng.uniform(150, 255, star_count),
            rng.uniform(150, 255, star_count),
            rng.uniform(170, 255, star_count),
        ],
        axis=1,
    ).astype(np.float32)
    star_phase = rng.uniform(0, math.tau, star_count).astype(np.float32)
    stars = (star_x, star_y, star_color, star_phase)

    try:
        for i in range(total):
            writer.write(
                _draw_frame(
                    i, total, fps, width, height, horizon, sun_radius, grids, stars
                )
            )
    finally:
        writer.release()
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "demo.mp4",
        help="output video path (default: demo.mp4 in the project root)",
    )
    parser.add_argument("--seconds", type=float, default=6.0)
    parser.add_argument("--fps", type=float, default=24.0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    args = parser.parse_args()

    if args.seconds <= 0 or args.fps <= 0:
        parser.error("--seconds and --fps must be positive")
    if not (160 <= args.width <= 3840 and 90 <= args.height <= 2160):
        parser.error("dimensions must be between 160x90 and 3840x2160")

    frames = make_demo(args.out, args.seconds, args.fps, args.width, args.height)
    size = args.out.stat().st_size
    print(
        f"Wrote {args.out} ({args.width}x{args.height}, {frames} frames, "
        f"{args.fps:g} fps, {size / 1024:.0f} KB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
