"""Tests for video decoding, CLI commands and headless playback smoke tests."""

from __future__ import annotations

import contextlib
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from termvid.cli import main as cli_main
from termvid.player import play_video
from termvid.render import RenderConfig, char_grid_rows
from termvid.video import (
    VideoError,
    iter_video_frames_rgb,
    probe_video,
    read_image_rgb,
)


def write_test_video(path: Path, frames: int = 8, fps: float = 12.0) -> None:
    width, height = 64, 48
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        writer.release()
        raise unittest.SkipTest("OpenCV mp4v encoder is not available")
    for i in range(frames):
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:, :] = (200 - i * 15, 60, 30 + i * 25)  # BGR
        x0 = i * width // frames
        x1 = max(x0 + 1, (i + 1) * width // frames)
        frame[:, x0:x1] = (255, 255, 255)
        writer.write(frame)
    writer.release()


def write_test_image(path: Path) -> None:
    image = np.zeros((20, 40, 3), dtype=np.uint8)
    image[:, :20] = (255, 255, 255)  # left half white, right half black
    ok = cv2.imwrite(str(path), image)
    if not ok:
        raise unittest.SkipTest("OpenCV PNG encoder is not available")


def run_cli(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli_main(args)
    return code, out.getvalue(), err.getvalue()


class VideoTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="termvid_test_")
        cls.tmp = Path(cls._tmp.name)
        cls.video = cls.tmp / "test.mp4"
        cls.png = cls.tmp / "test.png"
        write_test_video(cls.video)
        write_test_image(cls.png)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()


class VideoDecodeTests(VideoTestCase):
    def test_probe_video(self) -> None:
        info = probe_video(self.video)
        self.assertEqual((info.width, info.height), (64, 48))
        self.assertAlmostEqual(info.fps, 12.0, delta=0.1)
        self.assertEqual(info.frame_count, 8)
        self.assertAlmostEqual(info.duration, 8 / 12, delta=0.1)

    def test_missing_file_errors(self) -> None:
        missing = self.tmp / "nope.mp4"
        with self.assertRaises(VideoError):
            probe_video(missing)
        with self.assertRaises(VideoError):
            read_image_rgb(self.tmp / "nope.png")

    def test_iter_frames_and_limit(self) -> None:
        frames = list(iter_video_frames_rgb(self.video))
        self.assertEqual(len(frames), 8)
        self.assertEqual(frames[0][0], 0)
        self.assertEqual(frames[0][1].shape, (48, 64, 3))
        # H.264-like lossy compression shifts colors slightly; check RGB (not BGR).
        r, g, b = (int(v) for v in frames[0][1][0, 63])
        self.assertAlmostEqual(r, 30, delta=12)
        self.assertAlmostEqual(g, 60, delta=12)
        self.assertAlmostEqual(b, 200, delta=12)
        r, g, b = (int(v) for v in frames[0][1][0, 0])
        self.assertGreater(min(r, g, b), 240)  # white bar at left
        self.assertEqual(len(list(iter_video_frames_rgb(self.video, max_frames=3))), 3)

    def test_read_image_rgb_shape(self) -> None:
        image = read_image_rgb(self.png)
        self.assertEqual(image.shape, (20, 40, 3))
        self.assertEqual(tuple(int(v) for v in image[0, 0]), (255, 255, 255))
        self.assertEqual(tuple(int(v) for v in image[0, 39]), (0, 0, 0))


class CliTests(VideoTestCase):
    def test_image_command(self) -> None:
        code, out, err = run_cli(
            [
                "image",
                str(self.png),
                "--width",
                "20",
                "--charset",
                " #",
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertNotIn("\x1b", out)
        lines = out.splitlines()
        expected_rows = char_grid_rows(20, 40, 20)
        self.assertEqual(len(lines), expected_rows)
        self.assertTrue(all(len(line) == 20 for line in lines))
        self.assertTrue(all(line == "#" * 10 + " " * 10 for line in lines))

    def test_image_invert(self) -> None:
        code, out, _ = run_cli(
            ["image", str(self.png), "--width", "20", "--charset", " #", "--invert"]
        )
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertTrue(all(line == " " * 10 + "#" * 10 for line in lines))

    def test_save_command_structure(self) -> None:
        out_path = self.tmp / "frames.txt"
        code, out, err = run_cli(
            [
                "save",
                str(self.video),
                "--out",
                str(out_path),
                "--width",
                "32",
                "--max-frames",
                "2",
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertIn("Saved 2 frames (32x12)", out)
        self.assertNotIn("\x1b", out)

        text = out_path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# termvid ASCII frames\n"))
        self.assertIn("# grid: 32x12", text)
        self.assertNotIn("\x1b", text)
        lines = text.splitlines()
        separators = [line for line in lines if line.startswith("--- frame ")]
        self.assertEqual(separators, ["--- frame 0 t=0.000s ---", "--- frame 1 t=0.083s ---"])
        body = [
            line
            for line in lines
            if not line.startswith("#") and not line.startswith("--- frame ")
        ]
        self.assertEqual(len(body), 2 * 12)
        self.assertTrue(all(len(line) == 32 for line in body))

    def test_save_custom_charset(self) -> None:
        out_path = self.tmp / "frames_ramp.txt"
        code, _, err = run_cli(
            [
                "save",
                str(self.video),
                "--out",
                str(out_path),
                "--width",
                "10",
                "--max-frames",
                "1",
                "--charset",
                " .#",
                "--invert",
            ]
        )
        self.assertEqual(code, 0, err)
        lines = out_path.read_text(encoding="utf-8").splitlines()
        rows = char_grid_rows(10, 64, 48)
        body = [
            line
            for line in lines
            if not line.startswith("#") and not line.startswith("--- frame ")
        ]
        self.assertEqual(len(body), rows)
        self.assertTrue(all(len(line) == 10 for line in body))
        self.assertTrue(set("".join(body)) <= set(" .#"))

    def test_save_all_frames(self) -> None:
        out_path = self.tmp / "frames_all.txt"
        code, out, err = run_cli(
            ["save", str(self.video), "--out", str(out_path), "--width", "20"]
        )
        self.assertEqual(code, 0, err)
        text = out_path.read_text(encoding="utf-8")
        self.assertEqual(text.count("--- frame "), 8)
        self.assertIn("Saved 8 frames (20x8)", out)

    def test_save_creates_parent_directory(self) -> None:
        out_path = self.tmp / "nested" / "dir" / "frames.txt"
        code, _, err = run_cli(
            ["save", str(self.video), "--out", str(out_path), "--width", "20", "--max-frames", "1"]
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(out_path.is_file())

    def test_missing_inputs_return_clean_error(self) -> None:
        code, _, err = run_cli(["play", str(self.tmp / "missing.mp4")])
        self.assertEqual(code, 1)
        self.assertIn("termvid: error: file not found", err)
        self.assertNotIn("Traceback", err)

        code, _, err = run_cli(["image", str(self.tmp / "missing.png")])
        self.assertEqual(code, 1)
        self.assertIn("file not found", err)

        code, _, err = run_cli(
            ["save", str(self.tmp / "missing.mp4"), "--out", str(self.tmp / "x.txt")]
        )
        self.assertEqual(code, 1)
        self.assertIn("file not found", err)

    def test_bad_options_exit_code_2(self) -> None:
        cases = [
            (["image", str(self.png), "--width", "5"], "--width must be between 10 and 500"),
            (["image", str(self.png), "--contrast", "9"], "--contrast must be between 0.0 and 4.0"),
            (["play", str(self.video), "--fps", "0"], "--fps must be between 0.5 and 240"),
            (["play", str(self.video), "--max-frames", "0"], "--max-frames must be at least 1"),
            (["image", str(self.png), "--charset", ""], "charset must not be empty"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as caught:
                        cli_main(args)
                self.assertEqual(caught.exception.code, 2)
                self.assertIn(expected, err.getvalue())

    def test_play_cli_smoke_headless(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli_main(
                [
                    "play",
                    str(self.video),
                    "--style",
                    "green",
                    "--width",
                    "40",
                    "--fps",
                    "6",
                    "--max-frames",
                    "1",
                ]
            )
        self.assertEqual(code, 0)
        output = buf.getvalue()
        self.assertIn("\x1b[?1049h", output)
        self.assertTrue(output.endswith("\x1b[?1049l"))
        self.assertIn("38;2;0;", output)
        self.assertIn("space pause  q quit", output)


class ScriptedKeyReader:
    """Fake key reader returning scripted keys relative to playback start.

    The clock starts on the first ``read_keys`` call, i.e. after setup and the
    first frame decode, which keeps pause/quit tests independent of startup time.
    """

    def __init__(self) -> None:
        self.events: list[tuple[float, str]] = []
        self._started = False
        self._start = 0.0

    def __enter__(self) -> "ScriptedKeyReader":
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False

    def read_keys(self) -> list[str]:
        now = time.monotonic()
        if not self._started:
            self._started = True
            self._start = now
        elapsed = now - self._start
        due = [key for at, key in self.events if elapsed >= at]
        self.events = [(at, key) for at, key in self.events if elapsed < at]
        return due


class PlayerTests(VideoTestCase):
    def test_play_blocks_two_frames_headless(self) -> None:
        buf = io.StringIO()
        cfg = RenderConfig(style="blocks", charset=" .#")
        with contextlib.redirect_stdout(buf):
            stats = play_video(self.video, cfg, fps_cap=4.0, max_frames=2)
        output = buf.getvalue()
        self.assertEqual(stats.shown, 2)
        self.assertEqual(stats.dropped, 0)
        self.assertEqual(stats.loops_completed, 0)
        self.assertIn("\u2580", output)
        self.assertIn("48;2;", output)
        self.assertIn("blocks", output)
        self.assertIn("\x1b[?1049h", output)
        self.assertTrue(output.endswith("\x1b[?1049l"))

    def test_play_single_frame_classic_headless(self) -> None:
        buf = io.StringIO()
        cfg = RenderConfig(style="classic", width=40)
        with contextlib.redirect_stdout(buf):
            stats = play_video(self.video, cfg, fps_cap=24.0, max_frames=1)
        output = buf.getvalue()
        self.assertEqual((stats.shown, stats.dropped), (1, 0))
        self.assertIn("38;2;", output)
        self.assertTrue(output.endswith("\x1b[?1049l"))

    def test_q_quits_early(self) -> None:
        keys = ScriptedKeyReader()
        keys.events = [(0.11, "q")]
        buf = io.StringIO()
        with patch("termvid.player.KeyReader", return_value=keys):
            with contextlib.redirect_stdout(buf):
                stats = play_video(self.video, RenderConfig(style="mono"), fps_cap=12.0)
        output = buf.getvalue()
        # Without quitting, 8 frames at 12 fps would run for about 0.58 s and
        # show all 8 frames. "q" arrives before the third frame's slot (0.167 s).
        self.assertEqual(stats.shown, 2)
        self.assertLess(stats.elapsed, 0.4)
        self.assertTrue(output.endswith("\x1b[?1049l"))

    def test_space_pauses_and_resumes(self) -> None:
        keys = ScriptedKeyReader()
        keys.events = [(0.10, " "), (0.50, " ")]
        buf = io.StringIO()
        with patch("termvid.player.KeyReader", return_value=keys):
            with contextlib.redirect_stdout(buf):
                stats = play_video(
                    self.video,
                    RenderConfig(style="mono"),
                    fps_cap=12.0,
                    max_frames=3,
                )
        output = buf.getvalue()
        self.assertEqual(stats.shown, 3)
        # Unpaused, 3 frames at 12 fps take ~0.167 s. The 0.40 s pause must be
        # added on top, so playback should take at least 0.5 s.
        self.assertGreaterEqual(stats.elapsed, 0.5)
        self.assertIn(" PAUSED  |  space resume  q quit", output)
        self.assertIn("space pause  q quit", output)
        self.assertTrue(output.endswith("\x1b[?1049l"))

    def test_invalid_playback_arguments(self) -> None:
        with self.assertRaises(ValueError):
            play_video(self.video, RenderConfig(), fps_cap=0)
        with self.assertRaises(ValueError):
            play_video(self.video, RenderConfig(), max_frames=0)


if __name__ == "__main__":
    unittest.main()
