# ASCII ART GEN

Play videos as **colored ASCII art inside your terminal** — and convert images
or videos to plain-text ASCII. Silent by design, fully local, no browser or
audio needed.

```text
  classic   colored ASCII characters (default)
  blocks    colored half-blocks — smoother, more detail
  green     phosphor-green CRT terminal look
  mono      light-gray characters on black — fastest
```

Works on Windows (PowerShell, CMD, Windows Terminal) and should also run on
macOS/Linux terminals. Press `q`, `Q` or `Esc` to quit, `Space` to pause/resume.

## Preview

Plain-text preview of one frame from the included `demo.mp4` (`classic` style,
64 columns; colors are not shown here):

```text
................................................................
..................:::::::::::::::::::...........................
::::::::::::::::::::::::------::::::::::::::::::::::::::::::::::
::::::::::::::::::------------------::::::::::::::::::::::::::::
::::::::::::::------==============------:::::::::::::::::::::::
-----------------====++++*##**+++====---------------------------
--------------=====+++*#%%%%%%#*+++=====--:+=-------------------
=================+++***%%%%%%%%***+++=====-*#===================
===============++++****#%%%%%%#****++++=+*-*%%+=================
==++++++++++++++++****##########****++++**-*%%%*++=+++++++++++++
++++++++++++++++******##########**********=#%%%%#+++++++++++++++
========================+*##*+=======:::::.:::::-===============
------------------------=++*++=-------:........:----------------
------------------------=++++=----------------------------------
-:::::--:::::::::::------=====--::::::--:::::--:::::::::::--::::
::::::::::::::::::::::---------:::::::::::::::::::::::::::::::::
:::::::.::::::.:.::::::::----:::::::::::::::::::::.::.::::::::::
.......................:::::::::................................
```

## Requirements

- **Python 3.10+** (tested on Python 3.11)
- A terminal with **truecolor ANSI** support and a **monospace font** —
  **Windows Terminal** is strongly recommended on Windows
- No system FFmpeg install, no audio libraries, no API keys

## Install from a fresh clone

Run these commands from the folder containing `pyproject.toml` (the repo root).

### Windows (PowerShell)

```powershell
git clone https://github.com/parthh-06/ascii-art-generator.git
cd ascii-art-generator

# 1. Create a private virtual environment inside the project
py -3.11 -m venv .venv

# 2. Install termvid + its dependencies into that venv
.\.venv\Scripts\python.exe -m pip install -e .

# 3. Play the included demo right away (no activation needed)
.\.venv\Scripts\termvid.exe play demo.mp4
```

No `py` launcher? Use `python -m venv .venv` (or `python3`). If `python` opens
the Microsoft Store, install Python 3.11/3.12 from python.org or use
`py -3.11`.

**Optional — activate the venv** so you can just type `termvid`:

```powershell
.\.venv\Scripts\Activate.ps1
termvid play demo.mp4
```

If PowerShell blocks `Activate.ps1`, either run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or skip activation
and use `.\.venv\Scripts\termvid.exe` (or `.\termvid.bat`) instead.

### CMD

```bat
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\termvid.exe play demo.mp4
```

Or activate with `.venv\Scripts\activate.bat` and run `termvid play demo.mp4`.

### macOS / Linux

```bash
git clone https://github.com/parthh-06/ascii-art-generator.git
cd ascii-art-generator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
termvid play demo.mp4
```

The Windows player has been tested the most; macOS/Linux use the same renderer
with a POSIX terminal input path. If the terminal doesn't support truecolor,
colors may look wrong — use a modern terminal such as Windows Terminal,
iTerm2, WezTerm, Kitty or GNOME Terminal.

### Windows launcher (`termvid.bat`)

After the setup above, the repo root also has a launcher:

```powershell
.\termvid.bat play demo.mp4
```

- It prefers the project-local `.venv`, so it works for fresh clones.
- It also understands a file path as the first argument, so **dropping a video
  file onto `termvid.bat` in File Explorer plays it immediately**.
- If no local `.venv` exists, it falls back to another Python environment or
  `python` on `PATH`.

## Quick usage

Once your venv is active, `termvid` is the command (without activation, use
`.\.venv\Scripts\termvid.exe` instead):

```powershell
# Play the bundled 6-second demo
termvid play demo.mp4

# Play your own video (quote paths containing spaces)
termvid play "C:\Videos\clip.mp4"

# Smoother, higher-detail half-block look
termvid play demo.mp4 --style blocks

# Green CRT look, looping forever
termvid play demo.mp4 --style green --loop

# Convert one image to plain ASCII (prints to stdout)
termvid image photo.jpg --width 80

# Save video frames as plain-text ASCII
termvid save demo.mp4 --out demo.txt --max-frames 24
```

## Commands

### `play` — watch a video in the terminal

```text
termvid play VIDEO [--style classic|blocks|green|mono]
                   [--width COLS] [--fps N] [--loop] [--max-frames N]
                   [--charset RAMP] [--invert] [--contrast N] [--brightness N]
```

| Key               | Action                      |
| ----------------- | --------------------------- |
| `q` / `Q` / `Esc` | Quit immediately            |
| `Space`           | Pause / resume              |
| `Ctrl+C`          | Quit (terminal is restored) |

- **Auto-fit:** the grid fits your current terminal, leaving one column and the
  bottom row free for the status bar. Resize the terminal during playback and
  the next frame re-fits.
- **`--width COLS`:** request an ASCII width (10–500). It is clamped and
  shrunk automatically if it would not fit vertically.
- **`--fps N`:** frame-rate cap, 0.5–240, default **24**. A slower source keeps
  its own rate. If rendering falls behind, late frames are dropped so playback
  stays close to real time.
- **`--loop`:** restart from the beginning when the video ends.
- **`--max-frames N`:** stop after N frames — handy for testing terminal
  compatibility in a second.
- **Status bar:** shows keys, source → grid size, style, and FPS. While paused
  it switches to a yellow `PAUSED` state.
- **No audio:** audio tracks are ignored completely.

### `image` — convert one image to plain text

```text
termvid image IMAGE [--width COLS] [--charset RAMP] [--invert]
                    [--contrast N] [--brightness N]
```

- Prints plain characters (no ANSI colors), default width **100** columns.
- Reads normal formats OpenCV supports: PNG, JPG/JPEG, BMP, WebP, TIFF, etc.
- Output is UTF-8, so it redirects cleanly:

  ```powershell
  termvid image photo.jpg --width 80 > photo.txt
  ```

### `save` — export every frame as plain text

```text
termvid save VIDEO --out FILE [--width COLS] [--max-frames N]
                   [--charset RAMP] [--invert] [--contrast N] [--brightness N]
```

Writes one UTF-8 text file (`-o` is a short alias for `--out`):

```text
# termvid ASCII frames
# source: demo.mp4 (640x360, 24.000 fps, 144 frames)
# grid: 100x28 | charset: ' .:-=+*#%@'
#
--- frame 0 t=0.000s ---
...28 lines of 100 characters...
--- frame 1 t=0.042s ---
...
```

- Plain text only (no color escapes). Each frame's lines are exactly `COLS`
  characters wide, with spaces preserved.
- **With no `--max-frames`, every frame is exported.** Output grows fast
  (roughly `COLS x rows x frames` characters), so use `--max-frames` and/or a
  smaller `--width` for long videos.
- Missing parent folders in `--out` are created automatically.
- `--charset`, `--invert`, `--contrast`, `--brightness` work the same as in
  `play`/`image` (character mapping only).

## Styles

| Style               | What it draws                                                        | Best for                                               |
| ------------------- | -------------------------------------------------------------------- | ------------------------------------------------------ |
| `classic` (default) | Colored ASCII characters from the ramp; spaces stay uncolored        | The classic ASCII-art look with color                  |
| `blocks`            | `▀` half-blocks, foreground = top pixel, background = bottom pixel   | Smoothest, highest-detail "video in the terminal" look |
| `green`             | Phosphor-green ASCII characters, brightness from dim to bright green | Retro CRT terminal vibe                                |
| `mono`              | Light-gray ASCII characters on black                                 | Maximum speed, minimal output                          |

`blocks` doubles vertical pixel resolution compared with the character styles;
it also produces the largest frames.

## Look options

Available on `play`, `image` and `save`:

| Option           | Default   | Notes                                                                                                                                                                    |
| ---------------- | --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `--charset RAMP` | `classic` | Preset `classic` = ` .:-=+*#%@`, preset `dense` = 70-character ramp, or any literal string from dark to bright. Quote ramps containing spaces, e.g. `--charset " .oO@"`. |
| `--invert`       | off       | Swaps dark/bright areas. For `blocks`, RGB colors are inverted.                                                                                                          |
| `--contrast N`   | `1.0`     | `0.0`–`4.0`, pivoting around mid-gray.                                                                                                                                   |
| `--brightness N` | `0.0`     | `-1.0`–`1.0`, added after contrast.                                                                                                                                      |

Charsets must be non-empty and cannot contain control characters (newlines,
tabs, ESC). Use single-width characters for predictable alignment.

```powershell
termvid play demo.mp4 --charset dense
termvid play demo.mp4 --charset " .oO@" --invert
termvid image photo.jpg --width 90 --contrast 1.3 --brightness 0.1
```

## Demo clip and benchmarks

`demo.mp4` is included in the repo: a 6-second, 640x360, 24 fps silent sunset
scene with a sun reflection, waves, a sailboat and birds. Regenerate it with:

```powershell
.\.venv\Scripts\python.exe scripts\make_demo.py
```

Run the benchmark:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py --video demo.mp4 --cols 120 --frames 30
```

Measured on the development laptop (i5-11400H, Python 3.11, OpenCV 5.1,
640x360 demo, 120x34 grid, 24 fps target). Timings are **Python rendering
only**; terminal write throughput is not included:

| Style     | Render ms/frame | Render-only max fps | Frame size | Output at 24 fps |
| --------- | --------------: | ------------------: | ---------: | ---------------: |
| `classic` |         9.27 ms |            ~108 fps |    71.6 KB |        1.68 MB/s |
| `blocks`  |        17.78 ms |             ~56 fps |   147.4 KB |        3.46 MB/s |
| `green`   |         5.82 ms |            ~172 fps |    61.1 KB |        1.43 MB/s |
| `mono`    |         2.76 ms |            ~363 fps |     4.1 KB |        0.10 MB/s |

Decode + BGR-to-RGB for `demo.mp4` measured 1.07 ms/frame. Real playback speed
also depends on your terminal, window size, font and GPU; if frames drop,
lower `--width` or `--fps`. Re-run the benchmark without `--video` to time a
synthetic 1280x720 frame instead.

## How it works

```text
video file
  └─ OpenCV VideoCapture (sequential decode, silent)
       └─ sample frame at target fps (skip source frames when needed)
            └─ resize to terminal grid, aspect-corrected for character cells
                 └─ render ANSI truecolor frame
                      └─ alternate screen + buffered write
```

- **Aspect:** a character cell is about twice as tall as it is wide, so rows
  are computed as `cols * (frame_h / frame_w) * 0.5`.
- **Each frame** is converted to RGB, resized once, brightness/contrast mapped
  in NumPy, and assembled into a single ANSI string. `classic`/`green` set
  foreground colors per character, `blocks` sets foreground + background per
  half-block cell, `mono` uses one color for the whole frame.
- **Timing:** frames are scheduled against a monotonic clock anchored when the
  first frame is ready. If rendering is more than 0.75 frame intervals late,
  that frame is skipped instead of letting playback drift. Pausing shifts the
  clock so playback resumes exactly where it stopped.
- **Terminal safety:** `play` uses the alternate screen buffer, hides the
  cursor and restores both on normal exit, `Ctrl+C`, or errors (plus a
  last-resort `atexit` cleanup). On Windows it enables ANSI VT processing for
  the console and restores the previous console mode on exit.

## Limitations

- **No audio.** Audio tracks are ignored completely; there is no mute flag or
  audio dependency.
- No seeking/timeline scrubbing; `play` is a playback player, not a TUI editor.
- Playback depends on codecs/containers supported by OpenCV's bundled FFmpeg.
  If a file cannot be opened/decoded, re-encode it (for example to H.264 MP4)
  with another tool.
- Colors require truecolor ANSI support. Windows Terminal works; very old
  consoles may show escape codes or wrong colors.
- `save` writes plain text only; it does not re-encode a colored video file.
- Custom Unicode ramps must be single-column characters; wide emoji break
  alignment.
- Terminal write speed is outside Python's control; `blocks` at large widths
  can exceed what the terminal can draw at 24 fps — the player drops frames to
  compensate, and lowering `--width`/`--fps` gives smoother results.
- Windows is the primary tested platform. macOS/Linux support is implemented
  but less exercised.
- Not designed for GitHub Codespaces/remote shells with tiny or non-interactive
  terminals; play locally in a real terminal.

## Troubleshooting

| Problem                                       | Fix                                                                                                                                              |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `termvid: command not found` / not recognized | Activate the venv (`.\.venv\Scripts\Activate.ps1`), or run `.\.venv\Scripts\termvid.exe` directly.                                               |
| PowerShell blocks `Activate.ps1`              | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or skip activation and use the `.exe` path.                                      |
| `python` opens Microsoft Store                | Use `py -3.11` (or install Python from python.org and tick "Add python.exe to PATH").                                                            |
| Colors are wrong / escape codes show up       | Use Windows Terminal or another truecolor ANSI terminal. Update Windows Terminal if needed.                                                      |
| Playback looks laggy                          | Lower `--width` (e.g. `--width 80`), lower `--fps` (e.g. `--fps 15`), or use `--style mono`; a smaller/maximized-but-not-tiny window also helps. |
| Video won't open                              | The codec may not be supported by OpenCV's bundled FFmpeg. Re-encode to H.264/AAC MP4 with another tool.                                         |
| Install fails while building dependencies     | Make sure you have internet access the first time; `pip install -e .` downloads NumPy/OpenCV and build tools.                                    |
| `pip install -e .` permission errors          | Run it through the venv's Python (`.\.venv\Scripts\python.exe -m pip install -e .`) and avoid installing globally.                               |

## Project layout

```text
.
├── pyproject.toml          packaging + `termvid` console script
├── README.md
├── termvid.bat             Windows launcher; drag-and-drop a video onto it
├── demo.mp4                generated 6-second demo clip
├── termvid/
│   ├── __main__.py         `python -m termvid` entry point
│   ├── cli.py              argparse CLI, image/save commands
│   ├── player.py           pacing, late-frame dropping, pause/quit keys
│   ├── render.py           grids, sizing, plain/ANSI rendering
│   ├── terminal.py         alternate screen, cursor/VT handling, key reader
│   └── video.py            OpenCV probing/decoding helpers
├── scripts/
│   ├── make_demo.py        generate demo.mp4
│   └── benchmark.py        render/decode speed benchmark
└── tests/
    ├── test_render.py      26 rendering/sizing tests
    ├── test_terminal.py    6 terminal/input tests
    └── test_cli_video.py   18 CLI/video/player tests (incl. scripted keys)
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

There are **50 tests**, covering:

- ASCII mapping, sizing/aspect-fit, ANSI frame structure for all 4 styles
- Terminal screen control, status truncation, cleanup on exceptions
- Video/image decoding, `save`/`image` command output, validation errors
- Headless playback smoke tests, simulated `q` quit, and `Space` pause/resume
- Error handling for missing files, bad options and wrong file types

Some tests create a tiny MP4/PNG with OpenCV in a temporary directory and skip
if the local OpenCV build lacks those encoders.

## Dependencies

- `numpy>=1.24`
- `opencv-python-headless>=4.8`

Declared in `pyproject.toml`; `pip install -e .` installs everything into your
virtual environment. No GPU, no system FFmpeg, no audio libraries.
