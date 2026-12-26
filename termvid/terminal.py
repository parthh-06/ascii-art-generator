"""Terminal session helpers: ANSI screen control and non-blocking key input."""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import time
from typing import Any, TextIO

BLACK_BG = "\x1b[48;2;0;0;0m"
RESET = "\x1b[0m"
ENTER_ALT_SCREEN = "\x1b[?1049h\x1b[?25l\x1b[48;2;0;0;0m\x1b[2J\x1b[H"
LEAVE_ALT_SCREEN = "\x1b[0m\x1b[?25h\x1b[?1049l"

# Windows console mode flag: interpret ANSI escape sequences.
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004


def _enable_vt(stream: TextIO) -> tuple[Any, Any, int] | None:
    """Turn on ANSI escape processing for a Windows console.

    Returns state for :func:`_restore_vt`, or ``None`` when nothing was changed
    (non-Windows, non-console stdout, or VT already enabled).
    """
    if os.name != "nt" or stream is not sys.stdout or not hasattr(stream, "buffer"):
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
        kernel32.GetStdHandle.restype = wintypes.HANDLE
        kernel32.GetConsoleMode.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetConsoleMode.restype = wintypes.BOOL

        handle = kernel32.GetStdHandle(wintypes.DWORD(0xFFFFFFF5))  # -11
        if not handle or handle == wintypes.HANDLE(-1).value:
            return None
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return None
        old_mode = mode.value
        if old_mode & _ENABLE_VIRTUAL_TERMINAL_PROCESSING:
            return None
        if not kernel32.SetConsoleMode(
            handle, old_mode | _ENABLE_VIRTUAL_TERMINAL_PROCESSING
        ):
            return None
        return (kernel32, handle, old_mode)
    except Exception:
        return None


def _restore_vt(state: tuple[Any, Any, int] | None) -> None:
    if state is None:
        return
    kernel32, handle, old_mode = state
    try:
        kernel32.SetConsoleMode(handle, old_mode)
    except Exception:
        pass


class Terminal:
    """Context manager for the alternate screen with a black background.

    Entering switches to the alternate screen buffer, hides the cursor and
    clears the screen. Exiting always restores the cursor, the original screen
    and the console mode, even if playback raised or was interrupted
    (``atexit`` is a last-resort safety net).
    """

    def __init__(self, stream: TextIO | None = None) -> None:
        self.stream = stream if stream is not None else sys.stdout
        self._vt_state: tuple[Any, Any, int] | None = None
        self._entered = False
        self._atexit_registered = False

    def _write(self, text: str) -> None:
        if hasattr(self.stream, "buffer"):
            self.stream.buffer.write(text.encode("utf-8"))  # type: ignore[union-attr]
            self.stream.buffer.flush()  # type: ignore[union-attr]
        else:
            self.stream.write(text)
            self.stream.flush()

    def __enter__(self) -> "Terminal":
        self._vt_state = _enable_vt(self.stream)
        self._entered = True
        atexit.register(self._emergency_restore)
        self._atexit_registered = True
        self._write(ENTER_ALT_SCREEN)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        try:
            self.restore()
        finally:
            if self._atexit_registered:
                atexit.unregister(self._emergency_restore)
                self._atexit_registered = False
        return False

    def restore(self) -> None:
        """Leave the alternate screen and restore cursor/console state."""
        if not self._entered:
            _restore_vt(self._vt_state)
            self._vt_state = None
            return
        self._entered = False
        try:
            self._write(LEAVE_ALT_SCREEN)
        except Exception:
            pass
        finally:
            _restore_vt(self._vt_state)
            self._vt_state = None

    def _emergency_restore(self) -> None:
        self.restore()

    def size(self) -> tuple[int, int]:
        """Current terminal size as (columns, rows)."""
        size = shutil.get_terminal_size(fallback=(100, 30))
        return max(1, int(size.columns)), max(1, int(size.lines))

    def draw(
        self,
        frame: str,
        status: str | None,
        term_cols: int,
        term_rows: int,
        paused: bool = False,
        clear: bool = False,
    ) -> None:
        """Write one full frame plus an optional status line on the last row.

        The frame is assumed to end with a reset sequence and to contain no
        newline after its last row. Column and row limits are enforced by the
        caller (see :func:`termvid.render.fit_grid`).
        """
        parts: list[str] = []
        if clear:
            parts.append(f"{BLACK_BG}\x1b[2J")
        parts.append("\x1b[H")
        parts.append(frame)

        if status is not None and term_rows >= 4:
            view_cols = max(1, term_cols - 1)
            text = status[:view_cols]
            padded = text + " " * (view_cols - len(text))
            color = "\x1b[38;2;255;214;102m" if paused else "\x1b[38;2;128;138;150m"
            parts.append(f"\x1b[{term_rows};1H{BLACK_BG}{color}{padded}{RESET}")

        self._write("".join(parts))


class KeyReader:
    """Non-blocking single-key reader that leaves Ctrl+C working.

    On Windows it uses ``msvcrt``; elsewhere it switches stdin to cbreak mode
    and uses ``select``. When stdin is not a TTY, key reading is disabled so
    redirected output and tests never block.
    """

    def __init__(self, stream: TextIO | None = None) -> None:
        self.stream = stream if stream is not None else sys.stdin
        self._active = False
        self._is_windows = os.name == "nt"
        self._msvcrt: Any = None
        self._fd: int | None = None
        self._termios: Any = None
        self._saved_attrs: Any = None

    def __enter__(self) -> "KeyReader":
        try:
            if not self.stream.isatty():
                return self
        except Exception:
            return self

        if self._is_windows:
            try:
                import msvcrt

                self._msvcrt = msvcrt
                self._active = True
            except Exception:
                self._active = False
        else:
            try:
                import termios
                import tty

                self._fd = self.stream.fileno()
                self._termios = termios
                self._saved_attrs = termios.tcgetattr(self._fd)
                tty.setcbreak(self._fd)
                self._active = True
            except Exception:
                self._active = False
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if self._saved_attrs is not None and self._fd is not None:
            try:
                self._termios.tcsetattr(
                    self._fd, self._termios.TCSADRAIN, self._saved_attrs
                )
            except Exception:
                pass
            self._saved_attrs = None
        self._active = False
        return False

    def read_keys(self) -> list[str]:
        """Return all keys currently waiting (empty list if none)."""
        if not self._active:
            return []
        keys: list[str] = []
        if self._is_windows:
            msvcrt = self._msvcrt
            try:
                while msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch in ("\x00", "\xe0"):
                        # Special key (arrows, F-keys): consume its second code.
                        if msvcrt.kbhit():
                            msvcrt.getwch()
                        continue
                    keys.append(ch)
            except Exception:
                self._active = False
            return keys

        import select

        try:
            while True:
                ready, _, _ = select.select([self._fd], [], [], 0)
                if not ready:
                    break
                data = os.read(self._fd, 1)  # type: ignore[arg-type]
                if not data:
                    break
                keys.append(data.decode("utf-8", errors="ignore"))
        except Exception:
            self._active = False
        return keys
