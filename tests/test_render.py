"""Tests for ASCII rendering, sizing and ANSI frames."""

from __future__ import annotations

import re
import unittest

import numpy as np

from termvid.render import (
    BLACK_BG,
    CHARSET_PRESETS,
    DENSE_CHARSET,
    DEFAULT_CHARSET,
    RESET,
    RenderConfig,
    RenderError,
    char_grid_rows,
    fit_grid,
    render_frame,
    render_text_frame,
    render_text_lines,
    resolve_charset,
    validate_charset,
)

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def solid(height: int, width: int, color: tuple[int, int, int]) -> np.ndarray:
    image = np.empty((height, width, 3), dtype=np.uint8)
    image[:, :] = color
    return image


class CharsetAndConfigTests(unittest.TestCase):
    def test_presets_and_literal(self) -> None:
        self.assertEqual(resolve_charset("classic"), DEFAULT_CHARSET)
        self.assertEqual(resolve_charset("dense"), DENSE_CHARSET)
        self.assertEqual(resolve_charset(" .oO@"), " .oO@")
        self.assertGreater(len(CHARSET_PRESETS["dense"]), len(CHARSET_PRESETS["classic"]))

    def test_validate_charset_rejects_empty_and_control_chars(self) -> None:
        validate_charset(" .#")
        for bad in ("", "ab\ncd", "ab\tcd", "\x1b[31m"):
            with self.assertRaises(RenderError, msg=repr(bad)):
                validate_charset(bad)

    def test_render_config_validation(self) -> None:
        RenderConfig(style="blocks", charset="AB", contrast=2.0, brightness=-0.2)
        with self.assertRaises(RenderError):
            RenderConfig(style="nope")
        with self.assertRaises(RenderError):
            RenderConfig(charset="")
        with self.assertRaises(RenderError):
            RenderConfig(contrast=-1.0)
        with self.assertRaises(RenderError):
            RenderConfig(brightness=float("nan"))
        with self.assertRaises(RenderError):
            RenderConfig(width=0)


class SizingTests(unittest.TestCase):
    def test_grid_rows_preserves_aspect(self) -> None:
        self.assertEqual(char_grid_rows(100, 1600, 900), 28)
        self.assertEqual(char_grid_rows(100, 800, 800), 50)
        self.assertEqual(char_grid_rows(60, 1920, 1080), 17)
        with self.assertRaises(RenderError):
            char_grid_rows(0, 100, 100)

    def test_fit_grid_auto_uses_terminal_without_wrapping(self) -> None:
        cols, rows = fit_grid(1600, 900, 100, 30)
        self.assertEqual((cols, rows), (99, 28))
        self.assertLessEqual(cols, 99)
        self.assertLessEqual(rows, 29)

    def test_fit_grid_shrinks_for_short_terminal(self) -> None:
        cols, rows = fit_grid(1600, 900, 200, 20, reserve_rows=1)
        self.assertLessEqual(cols, 199)
        self.assertLessEqual(rows, 19)
        self.assertGreaterEqual(cols, 10)
        self.assertEqual(rows, char_grid_rows(cols, 1600, 900))

    def test_fit_grid_respects_requested_width_when_it_fits(self) -> None:
        cols, rows = fit_grid(1600, 900, 200, 60, requested_width=60)
        self.assertEqual(cols, 60)
        self.assertEqual(rows, char_grid_rows(60, 1600, 900))

    def test_fit_grid_clamps_requested_width(self) -> None:
        cols, rows = fit_grid(1600, 900, 120, 10, requested_width=400)
        self.assertLessEqual(cols, 119)
        self.assertLessEqual(rows, 9)

    def test_fit_grid_portrait_video(self) -> None:
        cols, rows = fit_grid(1080, 1920, 80, 24, reserve_rows=1)
        self.assertLess(cols, 79)
        self.assertLessEqual(rows, 23)
        self.assertEqual(rows, char_grid_rows(cols, 1080, 1920))

    def test_fit_grid_tiny_terminal_stays_positive(self) -> None:
        cols, rows = fit_grid(1600, 900, 5, 3, reserve_rows=0)
        self.assertGreaterEqual(cols, 1)
        self.assertLessEqual(cols, 4)
        self.assertGreaterEqual(rows, 1)
        self.assertLessEqual(rows, 3)


class PlainTextRenderTests(unittest.TestCase):
    def test_black_and_white_map_to_ramp_ends(self) -> None:
        cfg = RenderConfig()
        black = render_text_frame(solid(8, 16, (0, 0, 0)), cfg, 8, 4)
        white = render_text_frame(solid(8, 16, (255, 255, 255)), cfg, 8, 4)
        mid = render_text_frame(solid(8, 16, (128, 128, 128)), cfg, 8, 4)
        self.assertEqual(black.splitlines(), [" " * 8] * 4)
        self.assertEqual(white.splitlines(), ["@" * 8] * 4)
        self.assertNotIn(" ", mid)
        self.assertNotIn("@", mid)
        self.assertNotIn("\x1b", mid)

    def test_custom_two_character_ramp(self) -> None:
        cfg = RenderConfig(charset="AB")
        black = render_text_lines(solid(4, 4, (0, 0, 0)), cfg, 2, 2)
        white = render_text_lines(solid(4, 4, (255, 255, 255)), cfg, 2, 2)
        self.assertEqual(black, ["AA", "AA"])
        self.assertEqual(white, ["BB", "BB"])

    def test_invert(self) -> None:
        cfg = RenderConfig(invert=True)
        black = render_text_lines(solid(4, 4, (0, 0, 0)), cfg, 4, 2)
        white = render_text_lines(solid(4, 4, (255, 255, 255)), cfg, 4, 2)
        self.assertEqual(black, ["@@@@", "@@@@"])
        self.assertEqual(white, ["    ", "    "])

    def test_contrast_and_brightness(self) -> None:
        dim = solid(4, 4, (64, 64, 64))
        flat = render_text_lines(dim, RenderConfig(contrast=2.0), 4, 2)
        self.assertEqual(flat, ["    ", "    "])

        no_contrast = render_text_lines(dim, RenderConfig(contrast=0.0), 4, 2)
        self.assertEqual(no_contrast, ["++++", "++++"])

        brighter = render_text_lines(dim, RenderConfig(brightness=0.5), 4, 2)
        darker = render_text_lines(dim, RenderConfig(brightness=-0.5), 4, 2)
        self.assertEqual(darker, ["    ", "    "])
        self.assertNotEqual(brighter, ["    ", "    "])

    def test_line_count_width_and_no_ansi(self) -> None:
        frame = np.zeros((90, 160, 3), dtype=np.uint8)
        frame[:, :80] = 255
        text = render_text_frame(frame, RenderConfig(), 40, 12)
        lines = text.split("\n")
        self.assertEqual(len(lines), 12)
        self.assertTrue(all(len(line) == 40 for line in lines))
        self.assertNotIn("\x1b", text)

    def test_grayscale_input_is_accepted(self) -> None:
        gray = np.full((4, 4), 255, dtype=np.uint8)
        self.assertEqual(
            render_text_lines(gray, RenderConfig(charset="AB"), 2, 2),
            ["BB", "BB"],
        )


class AnsiFrameTests(unittest.TestCase):
    def setUp(self) -> None:
        self.color = solid(8, 16, (255, 60, 20))
        self.cfg = RenderConfig(charset=" .:#")

    def test_classic_colored_frame(self) -> None:
        raw = render_frame(self.color, self.cfg, 8, 4)
        plain = render_text_frame(self.color, self.cfg, 8, 4, newline="\r\n")
        self.assertTrue(raw.startswith(RESET + BLACK_BG))
        self.assertTrue(raw.endswith(RESET))
        self.assertIn("\x1b[38;2;255;60;20m", raw)
        self.assertEqual(strip_ansi(raw), plain)
        self.assertEqual(len(plain.split("\r\n")), 4)

    def test_classic_skips_color_escapes_for_spaces(self) -> None:
        raw = render_frame(solid(4, 8, (0, 0, 0)), self.cfg, 8, 2)
        self.assertNotIn("38;2;", raw)
        self.assertEqual(strip_ansi(raw), "        \r\n        ")

    def test_green_frame(self) -> None:
        raw = render_frame(self.color, RenderConfig(style="green"), 8, 4)
        plain = render_text_frame(
            self.color, RenderConfig(style="green"), 8, 4, newline="\r\n"
        )
        self.assertIn("\x1b[38;2;0;", raw)
        self.assertNotIn("38;2;255;", raw)
        self.assertEqual(strip_ansi(raw), plain)

    def test_mono_frame_uses_one_color_sequence(self) -> None:
        raw = render_frame(self.color, RenderConfig(style="mono", charset=" .:#"), 8, 4)
        plain = render_text_frame(
            self.color, RenderConfig(style="mono", charset=" .:#"), 8, 4, newline="\r\n"
        )
        self.assertEqual(raw.count("38;2;"), 1)
        self.assertIn("\x1b[38;2;232;232;232m", raw)
        self.assertEqual(strip_ansi(raw), plain)

    def test_blocks_exact_top_bottom_colors(self) -> None:
        frame = np.empty((2, 2, 3), dtype=np.uint8)
        frame[0, :] = (255, 0, 0)  # top row red
        frame[1, :] = (0, 0, 255)  # bottom row blue
        raw = render_frame(frame, RenderConfig(style="blocks"), 2, 1)
        cell = "\x1b[38;2;255;0;0m\x1b[48;2;0;0;255m\u2580"
        self.assertEqual(raw, RESET + cell + cell + RESET)
        self.assertEqual(strip_ansi(raw), "\u2580\u2580")

    def test_blocks_invert_and_multiple_rows(self) -> None:
        frame = np.empty((2, 2, 3), dtype=np.uint8)
        frame[0, :] = (255, 0, 0)
        frame[1, :] = (0, 0, 255)
        raw = render_frame(frame, RenderConfig(style="blocks", invert=True), 2, 1)
        # Red inverts to cyan (0,255,255); blue inverts to yellow (255,255,0).
        self.assertIn("\x1b[38;2;0;255;255m\x1b[48;2;255;255;0m\u2580", raw)
        self.assertEqual(strip_ansi(raw), "\u2580\u2580")

    def test_blocks_output_shape_and_ignores_charset(self) -> None:
        frame = solid(60, 80, (90, 200, 30))
        raw = render_frame(frame, RenderConfig(style="blocks", charset="AB"), 10, 6)
        visible = strip_ansi(raw)
        lines = visible.split("\r\n")
        self.assertEqual(len(lines), 6)
        self.assertEqual(lines, ["\u2580" * 10] * 6)
        self.assertEqual(raw.count("\x1b[38;2;"), 60)
        self.assertEqual(raw.count("\x1b[48;2;"), 60)

    def test_blocks_brightness_darkens_pixels(self) -> None:
        frame = solid(4, 4, (255, 255, 255))
        raw = render_frame(
            frame, RenderConfig(style="blocks", brightness=-0.5), 2, 1
        )
        self.assertIn("\x1b[38;2;128;128;128m\x1b[48;2;128;128;128m\u2580", raw)

    def test_invalid_inputs_raise(self) -> None:
        with self.assertRaises(RenderError):
            render_frame(np.zeros((4, 4, 3), dtype=np.uint8), RenderConfig(), 0, 2)
        with self.assertRaises(RenderError):
            render_frame(np.zeros((4,), dtype=np.uint8), RenderConfig(), 2, 2)

    def test_input_array_not_modified(self) -> None:
        frame = solid(10, 10, (10, 20, 30))
        before = frame.copy()
        for style in ("classic", "green", "mono", "blocks"):
            render_frame(frame, RenderConfig(style=style), 5, 3)
        np.testing.assert_array_equal(frame, before)


if __name__ == "__main__":
    unittest.main()
