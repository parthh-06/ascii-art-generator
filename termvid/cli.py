"""Command-line interface for termvid."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .player import play_video
from .render import (
    STYLES,
    RenderConfig,
    RenderError,
    char_grid_rows,
    render_text_lines,
    resolve_charset,
    validate_charset,
)
from .video import (
    VideoError,
    iter_video_frames_rgb,
    probe_video,
    read_image_rgb,
)

EPILOG = """\
examples:
  termvid play clip.mp4
  termvid play clip.mp4 --style blocks --width 120
  termvid play clip.mp4 --style green --loop
  termvid image photo.png --width 80
  termvid save clip.mp4 --out clip.txt --max-frames 60

styles for "play":
  classic  colored ASCII characters (default)
  blocks   colored half-blocks, smoother and higher detail
  green    phosphor-green ASCII characters
  mono     light-gray ASCII characters on black
"""


def _add_look_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("look options")
    group.add_argument(
        "--charset",
        default="classic",
        metavar="RAMP",
        help=(
            "character ramp from dark to bright: preset name 'classic' or "
            "'dense', or a literal string such as \" .oO@\" (default: classic)"
        ),
    )
    group.add_argument(
        "--invert",
        action="store_true",
        help="invert brightness (or colors in blocks style)",
    )
    group.add_argument(
        "--contrast",
        type=float,
        default=1.0,
        metavar="N",
        help="contrast multiplier, 0.0 to 4.0 (default: 1.0)",
    )
    group.add_argument(
        "--brightness",
        type=float,
        default=0.0,
        metavar="N",
        help="brightness offset, -1.0 to 1.0 (default: 0.0)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termvid",
        description=(
            "Play videos as colored ASCII art in the terminal and convert "
            "videos or images to plain-text ASCII."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    # play -----------------------------------------------------------------
    play = sub.add_parser(
        "play",
        help="play a video in the terminal (silent)",
        description=(
            "Play a video inside the current terminal using ANSI truecolor. "
            "Keys: q, Q or Esc quit; Space pauses/resumes."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    play.add_argument("video", metavar="VIDEO", help="video file to play")
    play.add_argument(
        "--style",
        choices=STYLES,
        default="classic",
        help="rendering style (default: classic)",
    )
    play.add_argument(
        "--width",
        type=int,
        default=None,
        metavar="COLS",
        help="requested ASCII width; shrinks to fit the terminal (default: auto)",
    )
    play.add_argument(
        "--fps",
        type=float,
        default=24.0,
        metavar="N",
        help="frame-rate cap, 0.5 to 240 (default: 24)",
    )
    play.add_argument(
        "--loop", action="store_true", help="restart from the beginning at the end"
    )
    play.add_argument(
        "--max-frames",
        type=int,
        default=None,
        metavar="N",
        help="stop after handling N frames (useful for a quick test)",
    )
    _add_look_options(play)

    # image ----------------------------------------------------------------
    image = sub.add_parser(
        "image",
        help="convert one image to plain-text ASCII",
        description="Print an image as plain ASCII characters (no ANSI colors).",
    )
    image.add_argument("image", metavar="IMAGE", help="image file to convert")
    image.add_argument(
        "--width",
        type=int,
        default=100,
        metavar="COLS",
        help="output width in characters, 10 to 500 (default: 100)",
    )
    _add_look_options(image)

    # save -----------------------------------------------------------------
    save = sub.add_parser(
        "save",
        help="save every video frame as plain-text ASCII",
        description=(
            "Convert a video to plain ASCII frames in one text file. Each "
            "frame is preceded by a '--- frame N t=...s ---' header."
        ),
    )
    save.add_argument("video", metavar="VIDEO", help="video file to convert")
    save.add_argument(
        "-o",
        "--out",
        required=True,
        metavar="FILE",
        help="output text file",
    )
    save.add_argument(
        "--width",
        type=int,
        default=100,
        metavar="COLS",
        help="output width in characters, 10 to 500 (default: 100)",
    )
    save.add_argument(
        "--max-frames",
        type=int,
        default=None,
        metavar="N",
        help="save at most N frames",
    )
    _add_look_options(save)

    return parser


def _validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.command == "play":
        if args.width is not None and not (10 <= args.width <= 500):
            parser.error("--width must be between 10 and 500")
        if not (0.5 <= args.fps <= 240):
            parser.error("--fps must be between 0.5 and 240")
    else:
        if not (10 <= args.width <= 500):
            parser.error("--width must be between 10 and 500")

    max_frames = getattr(args, "max_frames", None)
    if max_frames is not None and max_frames < 1:
        parser.error("--max-frames must be at least 1")
    if not (0.0 <= args.contrast <= 4.0):
        parser.error("--contrast must be between 0.0 and 4.0")
    if not (-1.0 <= args.brightness <= 1.0):
        parser.error("--brightness must be between -1.0 and 1.0")

    try:
        charset = resolve_charset(args.charset)
        validate_charset(charset)
    except RenderError as exc:
        parser.error(f"--charset: {exc}")
    args.charset = charset


def _build_config(args: argparse.Namespace) -> RenderConfig:
    style = getattr(args, "style", "classic")
    return RenderConfig(
        style=style,
        width=args.width,
        charset=args.charset,
        invert=args.invert,
        brightness=args.brightness,
        contrast=args.contrast,
    )


def _write_stdout(text: str) -> None:
    """Write UTF-8 text directly so custom Unicode ramps work when redirected."""
    data = text + "\n"
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(data.encode("utf-8"))
        buffer.flush()
    else:
        sys.stdout.write(data)
        sys.stdout.flush()


def _format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def _cmd_play(args: argparse.Namespace, config: RenderConfig) -> int:
    play_video(
        Path(args.video),
        config,
        fps_cap=args.fps,
        loop=args.loop,
        max_frames=args.max_frames,
    )
    return 0


def _cmd_image(args: argparse.Namespace, config: RenderConfig) -> int:
    image = read_image_rgb(args.image)
    height, width = image.shape[:2]
    rows = char_grid_rows(args.width, width, height)
    lines = render_text_lines(image, config, args.width, rows)
    _write_stdout("\n".join(lines))
    return 0


def _cmd_save(args: argparse.Namespace, config: RenderConfig) -> int:
    out_path = Path(args.out).expanduser()
    info = probe_video(args.video)
    cols = args.width
    rows = char_grid_rows(cols, info.width, info.height)

    parent = out_path.parent
    if str(parent) not in ("", ".") and not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)

    frames = 0
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# termvid ASCII frames\n")
        handle.write(
            f"# source: {info.path} "
            f"({info.width}x{info.height}, {info.fps:.3f} fps, "
            f"{info.frame_count} frames)\n"
        )
        handle.write(
            f"# grid: {cols}x{rows} | charset: {config.charset!r}\n"
        )
        handle.write("#\n")
        for index, rgb in iter_video_frames_rgb(args.video, max_frames=args.max_frames):
            lines = render_text_lines(rgb, config, cols, rows)
            handle.write(f"--- frame {index} t={index / info.fps:.3f}s ---\n")
            handle.write("\n".join(lines))
            handle.write("\n")
            frames += 1

    if frames == 0:
        try:
            out_path.unlink()
        except OSError:
            pass
        raise VideoError(f"could not decode any video frames: {args.video}")

    size = out_path.stat().st_size
    plural = "" if frames == 1 else "s"
    print(
        f"Saved {frames} frame{plural} ({cols}x{rows}) to {out_path} "
        f"({_format_bytes(size)})"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _validate_args(parser, args)
    config = _build_config(args)
    try:
        if args.command == "play":
            return _cmd_play(args, config)
        if args.command == "image":
            return _cmd_image(args, config)
        if args.command == "save":
            return _cmd_save(args, config)
    except BrokenPipeError:
        return 0
    except (VideoError, RenderError, OSError) as exc:
        print(f"termvid: error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    parser.error(f"unknown command: {args.command}")
    return 2
