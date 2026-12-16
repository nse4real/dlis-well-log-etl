"""Render Cobalt + Taste-Skill architecture PNG and SVG visuals from design tokens.

Usage:
    .venv/Scripts/python.exe scripts/render_architecture.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_HTML = ROOT / "scripts" / "architecture_template.html"
OUT_PNG = ROOT / "docs" / "architecture.png"
OUT_SVG = ROOT / "docs" / "architecture.svg"

CHROME_PATHS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)


def _find_browser() -> Path:
    for candidate in CHROME_PATHS:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Neither Google Chrome nor Microsoft Edge was found.")


def render_png(out_path: Path = OUT_PNG) -> None:
    """Screenshot scripts/architecture_template.html at 1920x1080 in headless Chrome."""
    browser = _find_browser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    uri = TEMPLATE_HTML.resolve().as_uri()
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=1920,1080",
        "--virtual-time-budget=3500",
        f"--screenshot={out_path}",
        uri,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not out_path.exists():
        raise RuntimeError(f"Browser screenshot failed:\n{res.stderr}")


def _cut_path(x: int, y: int, w: int, h: int, cut: int = 14) -> str:
    """Return SVG path for Cobalt cut-opposite-corner rectangle (TL & BR beveled)."""
    return (
        f"M {x + cut} {y} L {x + w - 4} {y} "
        f"Q {x + w} {y} {x + w} {y + 4} L {x + w} {y + h - cut} "
        f"L {x + w - cut} {y + h} L {x + 4} {y + h} "
        f"Q {x} {y + h} {x} {y + h - 4} L {x} {y + cut} Z"
    )


def _card_block(
    x: int,
    y: int,
    w: int,
    h: int,
    idx: str,
    title: str,
    subtitle: str,
    rows: list[tuple[str, str, str | None]],
    *,
    accent: bool = False,
) -> str:
    stroke = "#1d4ed8" if accent else "#d6deeb"
    stroke_w = "1.4" if accent else "1"
    idx_col = "#1d4ed8" if accent else "#5e6b85"
    parts = [
        f'<path d="{_cut_path(x, y, w, h)}" fill="#ffffff" stroke="{stroke}" stroke-width="{stroke_w}"/>',
        f'<text x="{x + 18}" y="{y + 30}" fill="#192136" font-family="Familjen Grotesk, Segoe UI, sans-serif" '
        f'font-size="18" font-weight="600">{escape(title)}</text>',
        f'<text x="{x + w - 18}" y="{y + 30}" fill="{idx_col}" font-family="JetBrains Mono, Consolas, monospace" '
        f'font-size="12" font-weight="500" text-anchor="end">{escape(idx)}</text>',
        f'<line x1="{x + 18}" y1="{y + 42}" x2="{x + w - 18}" y2="{y + 42}" stroke="#d6deeb" stroke-width="1"/>',
        f'<text x="{x + 18}" y="{y + 62}" fill="#1d4ed8" font-family="JetBrains Mono, Consolas, monospace" '
        f'font-size="12">{escape(subtitle)}</text>',
    ]
    row_y = y + 88
    for i, (k, v, tone) in enumerate(rows):
        if i > 0:
            parts.append(
                f'<line x1="{x + 18}" y1="{row_y - 18}" x2="{x + w - 18}" '
                f'y2="{row_y - 18}" stroke="#eef2f8" stroke-width="1"/>'
            )
        k_fill = "#b91c1c" if tone == "alert" else "#192136"
        v_fill = "#047857" if tone == "ok" else "#5e6b85"
        parts.append(
            f'<text x="{x + 18}" y="{row_y}" fill="{k_fill}" font-family="IBM Plex Sans, Segoe UI, sans-serif" '
            f'font-size="13" font-weight="500">{escape(k)}</text>'
        )
        parts.append(
            f'<text x="{x + w - 18}" y="{row_y}" fill="{v_fill}" font-family="JetBrains Mono, Consolas, monospace" '
            f'font-size="11.5" text-anchor="end">{escape(v)}</text>'
        )
        row_y += 32
    return "\n  ".join(parts)


def render_svg(out_path: Path = OUT_SVG) -> None:
    """Write a crisp vector Cobalt + Taste-Skill SVG for GitHub README rendering."""
    cards = [
        _card_block(
            56,
            138,
            262,
            222,
            "01",
            "NSTA Open Data",
            "source_manifest.json",
            [
                ("Format", "Binary RP66 v1", None),
                ("Well UWI", "UKCS 206/05a-3", None),
                ("Operator", "Faroe Petroleum", None),
                ("File size", "540,372 bytes", None),
            ],
        ),
        _card_block(
            378,
            138,
            320,
            222,
            "02",
            "Azure Data Factory",
            "pl_dlis_well_log_etl",
            [
                ("Pre-warm", "GET /api/health_warmup", None),
                ("Manifest gate", "SHA-256 lookup", None),
                ("Raw copy", "HTTP to ADLS (3x retry)", None),
                ("SQL merge", "Parquet + SCD2 procs", None),
            ],
        ),
        _card_block(
            758,
            138,
            320,
            250,
            "03",
            "ADLS Gen2 (HNS)",
            "dlisetladlsn7m2uz",
            [
                ("raw/", "Immutable .DLIS", None),
                ("staging/", "5 Snappy Parquet tables", None),
                ("quarantine/", "Malformed + .error.json", "alert"),
                ("Schema lock", "pyarrow.Schema checked", None),
                ("Replay", "pl_dlis_quarantine_replay", None),
            ],
        ),
        _card_block(
            1138,
            138,
            306,
            250,
            "05",
            "Azure SQL Database",
            "dlis_well_logs",
            [
                ("dbo.well_metadata", "SCD Type 2 history", None),
                ("dbo.log_channels", "47 normalized curves", None),
                ("dbo.log_readings", "102,627 depth rows", None),
                ("dbo.etl_file_manifest", "SHA-256 deduplication", None),
                ("dbo.quality_alerts", "Contract & drift log", None),
            ],
        ),
        _card_block(
            606,
            436,
            444,
            274,
            "04",
            "Python 3.11 Function & Contract",
            "POST /api/parse_dlis (dlisio + YAML)",
            [
                ("Multi-frame decode", "Frames 2000T & 800T", None),
                ("Depth normalization", "0.1 in / ft to meters", None),
                ("Sentinel & alias rules", "PWLS map, -999.25 to NaN", None),
                ("Contract validation", "well_log_contract.yaml", None),
                ("Schema drift halt", "Column & dtype gate", "ok"),
            ],
            accent=True,
        ),
        _card_block(
            1138,
            458,
            306,
            252,
            "06",
            "Monitor, Alerting & IaC",
            "App Insights + Logic App + ARM",
            [
                ("Telemetry logs", "file, frame, error_type", None),
                ("Failure alert", "Logic App on HTTP 422", None),
                ("IaC templates", "azuredeploy + ADF ARM", None),
                ("CI pipeline", "ruff, mypy, 18 pytest", None),
            ],
        ),
    ]

    metrics = [
        (76, 538, "Activities green", "11 / 11", True, 21),
        (244, 538, "Channels normalized", "47", False, 21),
        (392, 538, "Depth readings", "102,627", False, 21),
        (76, 622, "Measured depth", "2165.6-2269.0m", False, 17),
        (244, 622, "Critical breaches", "0", True, 21),
        (392, 622, "Quarantine test", "HTTP 422", False, 21),
    ]
    metric_svg = []
    for mx, my, mlabel, mval, is_ok, fsize in metrics:
        col = "#6ee7b7" if is_ok else "#edf1f8"
        metric_svg.append(
            f'<line x1="{mx}" y1="{my}" x2="{mx + 122}" y2="{my}" stroke="#2b3552" stroke-width="1"/>\n'
            f'  <text x="{mx}" y="{my + 18}" fill="#98a4be" font-family="IBM Plex Sans, Segoe UI, sans-serif" '
            f'font-size="11.5">{escape(mlabel)}</text>\n'
            f'  <text x="{mx}" y="{my + 44}" fill="{col}" font-family="Familjen Grotesk, Segoe UI, sans-serif" '
            f'font-size="{fsize}" font-weight="600">{escape(mval)}</text>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 790" width="1500" height="790">
  <defs>
    <pattern id="dotGrid" width="20" height="20" patternUnits="userSpaceOnUse">
      <circle cx="10" cy="10" r="1" fill="#192136" fill-opacity="0.14"/>
    </pattern>
    <radialGradient id="dotFade" cx="50%" cy="52%" r="54%">
      <stop offset="35%" stop-color="#ffffff" stop-opacity="1"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <mask id="gridMask">
      <rect width="1500" height="790" fill="url(#dotFade)"/>
    </mask>
    <marker id="arrAccent" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5" fill="none" stroke="#1d4ed8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    </marker>
    <marker id="arrMuted" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5" fill="none" stroke="#8594ae" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    </marker>
    <marker id="arrAlert" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5" fill="none" stroke="#dc2626" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    </marker>
  </defs>

  <rect width="1500" height="790" fill="#f7f9fc"/>
  <rect width="1500" height="790" fill="url(#dotGrid)" mask="url(#gridMask)"/>

  <!-- Header -->
  <text x="56" y="64" fill="#192136" font-family="Familjen Grotesk, Segoe UI, sans-serif" font-size="34" font-weight="600" letter-spacing="-0.8">North Sea DLIS well log ETL pipeline on Azure</text>
  <text x="56" y="92" fill="#3a465f" font-family="IBM Plex Sans, Segoe UI, sans-serif" font-size="15">Binary RP66 v1 wireline ingestion, YAML contract enforcement, ADLS Gen2 Parquet staging, and SCD Type 2 SQL warehousing.</text>
  <text x="1444" y="64" fill="#5e6b85" font-family="JetBrains Mono, Consolas, monospace" font-size="12.5" text-anchor="end">Region: ukwest</text>
  <text x="1444" y="86" fill="#192136" font-family="JetBrains Mono, Consolas, monospace" font-size="12.5" font-weight="500" text-anchor="end">Target: UKCS Well 206/05a-3</text>
  <line x1="56" y1="112" x2="1444" y2="112" stroke="#d6deeb" stroke-width="1"/>

  <!-- Orthogonal connectors with Taste-Skill ports -->
  <path d="M 318 242 L 374 242" fill="none" stroke="#1d4ed8" stroke-width="1.8" marker-end="url(#arrAccent)"/>
  <circle cx="318" cy="242" r="3.5" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.8"/>

  <path d="M 698 242 L 754 242" fill="none" stroke="#1d4ed8" stroke-width="1.8" marker-end="url(#arrAccent)"/>
  <circle cx="698" cy="242" r="3.5" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.8"/>

  <path d="M 1078 242 L 1134 242" fill="none" stroke="#1d4ed8" stroke-width="1.8" marker-end="url(#arrAccent)"/>
  <circle cx="1078" cy="242" r="3.5" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.8"/>

  <!-- ADF -> Function trigger -->
  <path d="M 556 360 L 556 496 L 602 496" fill="none" stroke="#1d4ed8" stroke-width="1.8" stroke-linejoin="round" marker-end="url(#arrAccent)"/>
  <circle cx="556" cy="360" r="3.5" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.8"/>

  <!-- ADLS <-> Function -->
  <path d="M 862 388 L 862 432" fill="none" stroke="#8594ae" stroke-width="1.6" marker-end="url(#arrMuted)"/>
  <circle cx="862" cy="388" r="3.5" fill="#ffffff" stroke="#8594ae" stroke-width="1.6"/>
  <path d="M 946 436 L 946 392" fill="none" stroke="#1d4ed8" stroke-width="1.8" marker-end="url(#arrAccent)"/>
  <circle cx="946" cy="436" r="3.5" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.8"/>

  <!-- Function HTTP 422 -> Monitor / Logic App -->
  <path d="M 1050 568 L 1134 568" fill="none" stroke="#dc2626" stroke-width="1.6" stroke-dasharray="5 5" marker-end="url(#arrAlert)"/>
  <circle cx="1050" cy="568" r="3.5" fill="#ffffff" stroke="#dc2626" stroke-width="1.6"/>

  <!-- Monitor -> SQL manifest feedback -->
  <path d="M 1291 458 L 1291 392" fill="none" stroke="#8594ae" stroke-width="1.6" marker-end="url(#arrMuted)"/>
  <circle cx="1291" cy="458" r="3.5" fill="#ffffff" stroke="#8594ae" stroke-width="1.6"/>

  <!-- Route labels -->
  <rect x="470" y="396" width="174" height="22" rx="4" fill="#eef4ff" stroke="#1d4ed8" stroke-opacity="0.35"/>
  <text x="557" y="411" fill="#1d4ed8" font-family="JetBrains Mono, Consolas, monospace" font-size="11" text-anchor="middle">/health_warmup + /parse_dlis</text>

  <rect x="790" y="401" width="54" height="22" rx="4" fill="#f7f9fc" stroke="#d6deeb"/>
  <text x="817" y="416" fill="#3a465f" font-family="JetBrains Mono, Consolas, monospace" font-size="11" text-anchor="middle">.DLIS</text>

  <rect x="958" y="401" width="66" height="22" rx="4" fill="#eef4ff" stroke="#1d4ed8" stroke-opacity="0.35"/>
  <text x="991" y="416" fill="#1d4ed8" font-family="JetBrains Mono, Consolas, monospace" font-size="11" text-anchor="middle">Parquet</text>

  <rect x="1062" y="540" width="66" height="22" rx="4" fill="#fef2f2" stroke="#b91c1c" stroke-opacity="0.3"/>
  <text x="1095" y="555" fill="#b91c1c" font-family="JetBrains Mono, Consolas, monospace" font-size="11" text-anchor="middle">HTTP 422</text>

  <!-- Cards -->
  {chr(10).join("  " + c for c in cards)}

  <!-- Cobalt Graphite Verified Run Panel -->
  <path d="{_cut_path(56, 436, 480, 274)}" fill="#192033" stroke="#2b3552" stroke-width="1"/>
  <text x="76" y="468" fill="#edf1f8" font-family="Familjen Grotesk, Segoe UI, sans-serif" font-size="18" font-weight="600">Verified Azure run telemetry</text>
  <text x="516" y="468" fill="#8ea9ff" font-family="JetBrains Mono, Consolas, monospace" font-size="12" text-anchor="end">run 7d448d10</text>
  <line x1="76" y1="482" x2="516" y2="482" stroke="#2e3857" stroke-width="1"/>
  <text x="76" y="504" fill="#93c5fd" font-family="JetBrains Mono, Consolas, monospace" font-size="12">206_05a-_3_DWL_DWL_WIRE_258276498.DLIS</text>
  {chr(10).join("  " + m for m in metric_svg)}

  <!-- Footer -->
  <line x1="56" y1="740" x2="1444" y2="740" stroke="#d6deeb" stroke-width="1"/>
  <text x="56" y="766" fill="#3a465f" font-family="JetBrains Mono, Consolas, monospace" font-size="12.5">github.com/nse4real/dlis-well-log-etl</text>
  <text x="1444" y="766" fill="#5e6b85" font-family="IBM Plex Sans, Segoe UI, sans-serif" font-size="12.5" text-anchor="end">Senam Udoh, Azure Data Engineering</text>
</svg>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")


def main() -> None:
    """Regenerate both docs/architecture.svg and docs/architecture.png."""
    render_svg()
    render_png()
    print(f"Wrote {OUT_SVG} ({OUT_SVG.stat().st_size} bytes)")
    print(f"Wrote {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
