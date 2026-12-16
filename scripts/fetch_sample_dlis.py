"""Fetch real North Sea / UKCS DLIS sample files into data/sample/ for local ETL runs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "data" / "sample"
MANIFEST_PATH = ROOT / "contracts" / "source_manifest.json"


def download_file(url: str, dest: Path, timeout: int = 60) -> tuple[int, str]:
    """Download a file via streaming HTTP and return (byte_size, sha256_hex)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, stream=True, timeout=timeout)
    resp.raise_for_status()
    hasher = hashlib.sha256()
    size = 0
    with dest.open("wb") as fh:
        for chunk in resp.iter_content(chunk_size=65536):
            if chunk:
                fh.write(chunk)
                hasher.update(chunk)
                size += len(chunk)
    return size, hasher.hexdigest()


def main() -> None:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Missing manifest: {MANIFEST_PATH}")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for entry in manifest.get("sources", []):
        if not entry.get("auto_fetch", False):
            continue
        dest = SAMPLE_DIR / entry["file_name"]
        if dest.exists():
            sha = hashlib.sha256(dest.read_bytes()).hexdigest()
            print(f"[SKIP] {dest.name} already exists (sha256={sha[:12]}...)")
            continue
        print(f"[FETCH] {entry['file_name']} <- {entry['url']}")
        size, sha = download_file(entry["url"], dest)
        print(f"[OK] Saved {dest.name} ({size:,} bytes, sha256={sha})")


if __name__ == "__main__":
    main()
