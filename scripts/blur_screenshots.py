"""Blur sensitive Azure account email, tenant domain, and subscription IDs in screenshots.

Usage:
    .venv/Scripts/python.exe scripts/blur_screenshots.py
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"

# Coordinates in 1598x906 PNG space as (x, y, width, height)
URL_BAR_BOX = (120, 98, 1000, 42)
PORTAL_EMAIL_BOX = (1350, 142, 248, 46)
FUNC_SUBSCRIPTION_ID_BOX = (475, 536, 290, 42)

SCREENSHOT_BOXES: dict[str, tuple[tuple[int, int, int, int], ...]] = {
    "01_azure_resource_group.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
    "02_adls_gen2_containers.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
    "03_azure_function_endpoints.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX, FUNC_SUBSCRIPTION_ID_BOX),
    "04_adf_pipeline_authoring.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
    "05_adf_pipeline_run_succeeded.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
    "06_azure_sql_well_metadata.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
    "07_azure_sql_channels_and_readings.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
    "08_azure_monitor_and_quarantine.png": (URL_BAR_BOX, PORTAL_EMAIL_BOX),
}


def build_filter(boxes: tuple[tuple[int, int, int, int], ...]) -> str:
    """Build an ffmpeg split/crop/boxblur/overlay filter chain for PNG redaction."""
    steps: list[str] = []
    cur = "0:v"
    for idx, (x, y, w, h) in enumerate(boxes):
        base = f"b_{idx}"
        patch = f"p_{idx}"
        blurred = f"bl_{idx}"
        nxt = "vout" if idx == len(boxes) - 1 else f"v_{idx}"
        steps.append(f"[{cur}]split=2[{base}][{patch}]")
        steps.append(f"[{patch}]crop={w}:{h}:{x}:{y},boxblur=10:3[{blurred}]")
        steps.append(f"[{base}][{blurred}]overlay={x}:{y}[{nxt}]")
        cur = nxt
    return ";".join(steps)


def blur_screenshot(path: Path, boxes: tuple[tuple[int, int, int, int], ...]) -> None:
    """Apply blur boxes to one PNG screenshot in place using ffmpeg."""
    filter_complex = build_filter(boxes)
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_out = Path(tmp_dir) / path.name
        res = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(path),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                str(tmp_out),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg failed for {path.name}:\n{res.stderr}")
        shutil.copyfile(tmp_out, path)


def main() -> None:
    """Blur sensitive regions on all 8 Azure Portal screenshots."""
    for name, boxes in SCREENSHOT_BOXES.items():
        img_path = SCREENSHOTS_DIR / name
        if not img_path.exists():
            raise FileNotFoundError(f"Missing screenshot: {img_path}")
        blur_screenshot(img_path, boxes)
        print(f"Blurred {name} ({img_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
