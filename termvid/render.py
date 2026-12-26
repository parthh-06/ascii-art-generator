"""Frame-to-ASCII rendering: character grids, ANSI truecolor frames and sizing."""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

# Character ramps go from darkest (left) to brightest (right).
DEFAULT_CHARSET = " .:-=+*#%@"
DENSE_CHARSET = (
    " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
)
CHARSET_PRESETS = {
    "classic": DEFAULT_CHARSET,
    "dense": DENSE_CHARSET,
}
STYLES = ("classic", "blocks", "green", "mono")

# Terminal character cells are roughly twice as tall as they are wide.
CHAR_CELL_ASPECT = 0.5

ESC = "\x1b"
RESET = f"{ESC}[0m"
BLACK_BG = f"{ESC}[48;2;0;0;0m"
FG_PREFIX = f"{ESC}[38;2;"
BG_PREFIX = f"{ESC}[48;2;"
UPPER_HALF_BLOCK = "\u2580"  # "▀"


class RenderError(ValueError):
    """Invalid render configuration or frame input."""


def resolve_charset(value: str) -> str:
    """Resolve a preset name (``classic``, ``dense``) or return a literal ramp."""
    if value in CHARSET_PRESETS:
        return CHARSET_PRESETS[value]
    return value


def validate_charset(charset: str) -> None:
    if not charset:
        raise RenderError("charset must not be empty")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in charset):
        raise RenderError("charset must not contain control characters")


@dataclass(frozen=True)
class RenderConfig:
    """How a frame should look.

    ``width`` is only a requested width; the player fits it to the terminal.
    ``charset`` is the resolved literal ramp (not a preset name).
    """

    style: str = "classic"
    width: int | None = None
    charset: str = DEFAULT_CHARSET
    invert: bool = False
    brightness: float = 0.0
    contrast: float = 1.0

    def __post_init__(self) -> None:
        if self.style not in STYLES:
            raise RenderError(f"unknown style: {self.style!r}")
        if self.width is not None and self.width < 1:
            raise RenderError("width must be at least 1")
        validate_charset(self.charset)
        if not math.isfinite(self.contrast) or self.contrast < 0:
            raise RenderError("contrast must be a finite number >= 0")
        if not math.isfinite(self.brightness):
            raise RenderError("brightness must be finite")


def char_grid_rows(width: int, frame_width: int, frame_height: int) -> int:
    """Number of text rows needed so a character grid keeps the video aspect.

    Each character cell is about half as wide as it is tall, so a cell grid of
    ``cols x rows`` looks correct when ``rows = cols * (h / w) * 0.5``.
    The same row count is used for half-blocks, where each cell carries two
    vertical pixels.
    """
    if width < 1:
        raise RenderError("width must be at least 1")
    if frame_width <= 0 or frame_height <= 0:
        raise RenderError("frame dimensions must be positive")
    rows = width * (frame_height / frame_width) * CHAR_CELL_ASPECT
    return max(1, int(round(rows)))


def fit_grid(
    frame_width: int,
    frame_height: int,
    term_cols: int,
    term_rows: int,
    requested_width: int | None = None,
    reserve_rows: int = 1,
) -> tuple[int, int]:
    """Pick the largest grid that fits the terminal without wrapping.

    One column is always left unused because writing into the last cell of a
    line makes most terminals wrap. ``reserve_rows`` leaves room for the status
    bar. If ``requested_width`` is given, the grid shrinks further only when it
    would not fit vertically.
    """
    if frame_width <= 0 or frame_height <= 0:
        raise RenderError("frame dimensions must be positive")
    term_cols = max(1, int(term_cols))
    term_rows = max(1, int(term_rows))
    available_rows = max(1, term_rows - max(0, int(reserve_rows)))
    max_cols = max(1, term_cols - 1)

    if requested_width is None:
        cols = max_cols
    else:
        cols = max(1, min(int(requested_width), max_cols))

    while cols > 1:
        rows = char_grid_rows(cols, frame_width, frame_height)
        if rows <= available_rows:
            return cols, rows
        next_cols = int(cols * available_rows / rows)
        next_cols = max(1, min(cols - 1, next_cols))
        cols = next_cols

    rows = min(char_grid_rows(cols, frame_width, frame_height), available_rows)
    return cols, rows


def _as_rgb_array(rgb: np.ndarray) -> np.ndarray:
    arr = np.asarray(rgb)
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, axis=2)
    if arr.ndim != 3 or arr.shape[2] not in (3, 4):
        raise RenderError("frame must be an HxWx3 RGB array")
    if arr.shape[2] == 4:
        arr = arr[..., :3]
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    return np.ascontiguousarray(arr)


def _resize_rgb(rgb: np.ndarray, cols: int, rows: int) -> np.ndarray:
    src_h, src_w = rgb.shape[:2]
    shrinking = cols <= src_w and rows <= src_h
    interpolation = cv2.INTER_AREA if shrinking else cv2.INTER_LINEAR
    return cv2.resize(rgb, (int(cols), int(rows)), interpolation=interpolation)


def _luma(rgb_small: np.ndarray) -> np.ndarray:
    arr = rgb_small.astype(np.float32) / 255.0
    return arr[..., 0] * 0.299 + arr[..., 1] * 0.587 + arr[..., 2] * 0.114


def _adjust_gray(gray: np.ndarray, config: RenderConfig) -> np.ndarray:
    adjusted = (gray - 0.5) * config.contrast + 0.5 + config.brightness
    if config.invert:
        adjusted = 1.0 - adjusted
    return np.clip(adjusted, 0.0, 1.0)


def _gray_to_char_codes(gray: np.ndarray, ramp_len: int) -> np.ndarray:
    if ramp_len == 1:
        return np.zeros(gray.shape, dtype=np.int32)
    scaled = gray * (ramp_len - 1)
    return np.clip(np.floor(scaled + 0.5).astype(np.int32), 0, ramp_len - 1)


def _char_rows(
    rgb: np.ndarray, config: RenderConfig, cols: int, rows: int
) -> tuple[list[list[str]], np.ndarray, np.ndarray]:
    """Resize and map to characters. Returns (char rows, small RGB, gray)."""
    if cols < 1 or rows < 1:
        raise RenderError("grid dimensions must be positive")
    small = _resize_rgb(rgb, cols, rows)
    gray = _adjust_gray(_luma(small), config)
    ramp = np.array(list(config.charset))
    index = _gray_to_char_codes(gray, len(ramp))
    return ramp[index].tolist(), small, gray


def render_text_lines(
    rgb: np.ndarray,
    config: RenderConfig,
    cols: int,
    rows: int,
) -> list[str]:
    """Render plain characters only (no ANSI escapes)."""
    rgb = _as_rgb_array(rgb)
    chars, _, _ = _char_rows(rgb, config, cols, rows)
    return ["".join(char_row) for char_row in chars]


def render_text_frame(
    rgb: np.ndarray,
    config: RenderConfig,
    cols: int,
    rows: int,
    newline: str = "\n",
) -> str:
    """Render a plain-text frame."""
    return newline.join(render_text_lines(rgb, config, cols, rows))


def render_frame(
    rgb: np.ndarray,
    config: RenderConfig,
    cols: int,
    rows: int,
    newline: str = "\r\n",
) -> str:
    """Render an ANSI truecolor frame (one string, no trailing newline).

    - ``classic``: colored ASCII characters, spaces left uncolored.
    - ``green``: dim-to-bright phosphor-green characters.
    - ``mono``: light-gray characters on black (one escape for the whole frame).
    - ``blocks``: ``▀`` half-blocks with foreground = top pixel and
      background = bottom pixel, doubling vertical resolution.
    """
    if config.style not in STYLES:
        raise RenderError(f"unknown style: {config.style!r}")
    rgb = _as_rgb_array(rgb)
    if cols < 1 or rows < 1:
        raise RenderError("grid dimensions must be positive")

    if config.style == "blocks":
        return _render_blocks(rgb, config, cols, rows, newline)

    chars, small, gray = _char_rows(rgb, config, cols, rows)

    if config.style == "mono":
        body = newline.join("".join(row) for row in chars)
        return f"{RESET}{BLACK_BG}{ESC}[38;2;232;232;232m{body}{RESET}"

    lines: list[str] = []
    if config.style == "classic":
        colors = small.tolist()
        for char_row, color_row in zip(chars, colors):
            parts: list[str] = []
            append = parts.append
            for ch, (r, g, b) in zip(char_row, color_row):
                if ch == " ":
                    append(" ")
                else:
                    append(f"{FG_PREFIX}{r};{g};{b}m{ch}")
            lines.append("".join(parts))
    else:  # green
        levels = np.rint(32 + 223 * gray).astype(np.int32).tolist()
        for char_row, level_row in zip(chars, levels):
            parts = []
            append = parts.append
            for ch, level in zip(char_row, level_row):
                if ch == " ":
                    append(" ")
                else:
                    append(f"{FG_PREFIX}0;{level};0m{ch}")
            lines.append("".join(parts))

    return f"{RESET}{BLACK_BG}{newline.join(lines)}{RESET}"


def _render_blocks(
    rgb: np.ndarray, config: RenderConfig, cols: int, rows: int, newline: str
) -> str:
    """Half-block rendering: one cell = two vertical pixels (top fg, bottom bg)."""
    small = _resize_rgb(rgb, cols, rows * 2)
    pixels = small.astype(np.float32)
    if config.contrast != 1.0 or config.brightness != 0.0:
        pixels = (
            (pixels - 127.5) * config.contrast + 127.5 + config.brightness * 255.0
        )
    if config.invert:
        pixels = 255.0 - pixels
    pixels = np.clip(pixels, 0.0, 255.0)
    pixels = np.rint(pixels).astype(np.uint8)

    top_rows = pixels[0::2].tolist()
    bottom_rows = pixels[1::2].tolist()
    lines: list[str] = []
    for top_row, bottom_row in zip(top_rows, bottom_rows):
        parts: list[str] = []
        append = parts.append
        for (tr, tg, tb), (br, bg, bb) in zip(top_row, bottom_row):
            append(
                f"{FG_PREFIX}{tr};{tg};{tb}m"
                f"{BG_PREFIX}{br};{bg};{bb}m{UPPER_HALF_BLOCK}"
            )
        lines.append("".join(parts))
    return f"{RESET}{newline.join(lines)}{RESET}"
