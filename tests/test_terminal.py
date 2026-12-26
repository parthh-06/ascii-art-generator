"""Tests for terminal screen control and key input safety."""

from __future__ import annotations

import io
import unittest

from termvid.terminal import (
    ENTER_ALT_SCREEN,
    LEAVE_ALT_SCREEN,
    KeyReader,
    Terminal,
)


class TerminalTests(unittest.TestCase):
    def test_enter_draw_and_leave(self) -> None:
        stream = io.StringIO()
        with Terminal(stream=stream) as term:
            term.draw("FRAME", "STATUS", term_cols=20, term_rows=10, clear=True)
        output = stream.getvalue()
        self.assertTrue(output.startswith(ENTER_ALT_SCREEN))
        self.assertTrue(output.endswith(LEAVE_ALT_SCREEN))
        self.assertIn("FRAME", output)
        self.assertIn("\x1b[10;1H", output)
        self.assertIn("STATUS", output)
        self.assertNotIn("\x1b[?25l\x1b[?25l", output)

    def test_restores_on_exception(self) -> None:
        stream = io.StringIO()
        with self.assertRaises(RuntimeError):
            with Terminal(stream=stream) as term:
                term.draw("X", None, 20, 6)
                raise RuntimeError("boom")
        self.assertTrue(stream.getvalue().endswith(LEAVE_ALT_SCREEN))

    def test_status_is_truncated_padded_and_omitted_when_too_short(self) -> None:
        stream = io.StringIO()
        with Terminal(stream=stream) as term:
            term.draw("F", "A" * 50, term_cols=20, term_rows=10, paused=True)
            term.draw("F", "hidden", term_cols=20, term_rows=3)
        output = stream.getvalue()
        # View width is term_cols - 1 = 19, padded to 19 cells and never wrapped.
        self.assertIn("\x1b[10;1H", output)
        self.assertIn("A" * 19 + "\x1b[0m", output)
        self.assertNotIn("A" * 20, output)
        self.assertIn("\x1b[38;2;255;214;102m", output)  # paused color
        self.assertNotIn("hidden", output)

    def test_status_truncation_does_not_wrap(self) -> None:
        stream = io.StringIO()
        with Terminal(stream=stream) as term:
            term.draw("F", "0123456789", term_cols=11, term_rows=10)
        self.assertIn("0123456789\x1b[0m", stream.getvalue())  # 10 = cols - 1
        self.assertNotIn("01234567890", stream.getvalue())

    def test_exit_without_enter_is_harmless(self) -> None:
        stream = io.StringIO()
        Terminal(stream=stream).restore()
        self.assertEqual(stream.getvalue(), "")


class KeyReaderTests(unittest.TestCase):
    def test_non_tty_stream_is_inert(self) -> None:
        with KeyReader(io.StringIO()) as keys:
            self.assertEqual(keys.read_keys(), [])


if __name__ == "__main__":
    unittest.main()
