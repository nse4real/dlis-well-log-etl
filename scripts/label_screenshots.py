"""Add crisp step-by-step header banners to captured Azure Portal screenshots."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"

LABELS: list[tuple[str, str]] = [
    ("01_azure_resource_group.png", "Step 1/8 — Azure Resource Group (ADLS Gen2, ADF, Azure SQL, Function App, Logic App, Monitor)"),
    ("02_adls_gen2_containers.png", "Step 2/8 — ADLS Gen2 Storage Browser (raw/, staging/, quarantine/ Containers & Artifacts)"),
    ("03_azure_function_endpoints.png", "Step 3/8 — Python 3.11 Azure Function App (/api/parse_dlis & /api/health_warmup)"),
    ("04_adf_pipeline_authoring.png", "Step 4/8 — Azure Data Factory Studio: pl_dlis_well_log_etl Activity Chain"),
    ("05_adf_pipeline_run_succeeded.png", "Step 5/8 — Azure Data Factory Monitor: Pipeline Run Succeeded on Real UKCS 206/05a-3 DLIS"),
    ("06_azure_sql_well_metadata.png", "Step 6/8 — Azure SQL Query Editor: dbo.well_metadata (SCD Type 2) & dbo.etl_file_manifest"),
    ("07_azure_sql_channels_and_readings.png", "Step 7/8 — Azure SQL Query Editor: dbo.log_channels (47) & dbo.log_readings (102,627)"),
    ("08_azure_monitor_and_quarantine.png", "Step 8/8 — Azure Monitor / Application Insights & ADLS quarantine/ Error Sidecar Proof"),
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def add_banner(image_path: Path, label: str) -> None:
    """Prepend a dark-slate header banner with the step label onto a screenshot."""
    img = Image.open(image_path).convert("RGB")
    banner_h = 56
    out = Image.new("RGB", (img.width, img.height + banner_h), (7, 13, 25))
    draw = ImageDraw.Draw(out)
    draw.rectangle((0, 0, img.width, banner_h), fill=(15, 23, 42))
    draw.line([(0, banner_h - 2), (img.width, banner_h - 2)], fill=(56, 189, 248), width=2)
    draw.text((24, 15), label, fill=(248, 250, 252), font=_font(22))
    out.paste(img, (0, banner_h))
    out.save(image_path)


def main() -> None:
    for filename, label in LABELS:
        path = SCREENSHOTS_DIR / filename
        if not path.exists():
            print(f"[SKIP] Missing {path}")
            continue
        add_banner(path, label)
        print(f"[OK] Labelled {filename}")


if __name__ == "__main__":
    main()
