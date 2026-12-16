"""Render the stick-scene contact sheet and animated pipeline_story.gif via headless Chrome + ffmpeg.

Usage:
    .venv/Scripts/python.exe scripts/render_stick_gif.py --sheet
    .venv/Scripts/python.exe scripts/render_stick_gif.py
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STICK_DIR = ROOT / "scripts" / "stick_scene"
RENDER_HTML = STICK_DIR / "render.html"
OUT_GIF = ROOT / "docs" / "pipeline_story.gif"
SCRATCH_SHEET = Path(tempfile.gettempdir()) / "stick_render" / "contact_sheet.png"

CHROME_PATHS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)


def _find_browser() -> Path:
    for candidate in CHROME_PATHS:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Google Chrome or Microsoft Edge is required to render scenes.")


def _screenshot_grid(url_query: str, win_w: int, win_h: int, out_png: Path) -> None:
    browser = _find_browser()
    uri = f"{RENDER_HTML.resolve().as_uri()}?{url_query}"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={win_w},{win_h}",
            "--virtual-time-budget=2500",
            f"--screenshot={out_png}",
            uri,
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0 or not out_png.exists():
        raise RuntimeError(f"Chrome screenshot failed:\n{res.stderr}")


def render_contact_sheet(out_path: Path = SCRATCH_SHEET) -> None:
    """Render an 8-frame inspection contact sheet (4x2) matching stick-scene workflow."""
    frames = "idle:0,s:0.8,s:1.6,s:2.4,s:3.1,s:3.8,s:4.6,s:5.9"
    cols, fw, fh = 4, 480, 240
    query = f"sheet=1&cols={cols}&fw={fw}&fh={fh}&frames={frames}"
    _screenshot_grid(query, cols * fw, 2 * fh, out_path)
    print(f"Wrote contact sheet: {out_path}")


def render_gif(out_path: Path = OUT_GIF) -> None:
    """Render a smooth 15fps loop sprite sheet in Chrome and encode docs/pipeline_story.gif."""
    fps = 15
    fw, fh = 640, 260
    cols = 12
    # 0.8s idle pause + 6.4s action loop = 7.2s * 15fps = 108 frames -> 12x9 grid
    specs: list[str] = []
    idle_frames = int(0.8 * fps)
    for i in range(idle_frames):
        specs.append(f"idle:{i / fps:.3f}")
    action_frames = 108 - idle_frames
    for i in range(action_frames):
        t = (i / (action_frames - 1)) * 6.4
        specs.append(f"s:{t:.3f}")

    rows = (len(specs) + cols - 1) // cols
    query = f"sheet=0&cols={cols}&fw={fw}&fh={fh}&frames={','.join(specs)}"

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        sheet_png = tmp / "sprite_sheet.png"
        _screenshot_grid(query, cols * fw, rows * fh, sheet_png)

        # Slice tiles via ffmpeg into frame_%03d.png, then encode high-craft palette GIF
        for idx in range(len(specs)):
            r, c = divmod(idx, cols)
            x, y = c * fw, r * fh
            frame_png = tmp / f"frame_{idx:03d}.png"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(sheet_png),
                    "-vf",
                    f"crop={fw}:{fh}:{x}:{y}",
                    str(frame_png),
                ],
                check=True,
                capture_output=True,
            )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_gif = tmp / "out.gif"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                str(fps),
                "-i",
                str(tmp / "frame_%03d.png"),
                "-vf",
                "split[s0][s1];[s0]palettegen=max_colors=96:stats_mode=diff[p];[s1][p]paletteuse=dither=floyd_steinberg",
                str(tmp_gif),
            ],
            check=True,
            capture_output=True,
        )
        shutil.copyfile(tmp_gif, out_path)
    print(f"Wrote animated vignette: {out_path} ({out_path.stat().st_size} bytes)")


def main() -> None:
    """CLI entrypoint for sheet inspection or final GIF build."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sheet", action="store_true", help="Render contact sheet only.")
    args = parser.parse_args()
    if args.sheet:
        render_contact_sheet()
    else:
        render_gif()


if __name__ == "__main__":
    main()
