"""Dead-letter quarantine handler and Azure Monitor-compatible structured logging."""

from __future__ import annotations

import json
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dlis_etl.models import FrameAudit, QualityAlert


def get_structured_logger(name: str = "dlis_etl") -> logging.Logger:
    """Return a JSON-emitting logger compatible with Azure Monitor / Application Insights."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def emit_azure_monitor_log(
    logger: logging.Logger,
    *,
    event_type: str,
    file_name: str,
    frame_index: int = -1,
    error_type: str = "",
    severity: str = "INFO",
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Emit a structured JSON log line suitable for Azure Monitor Log Analytics queries."""
    payload = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "event_type": event_type,
        "severity": severity,
        "file_name": file_name,
        "frame_index": frame_index,
        "error_type": error_type,
        "details": details or {},
    }
    log_fn = logger.error if severity in ("ERROR", "CRITICAL") else logger.info
    log_fn(json.dumps(payload, default=str))
    return payload


def quarantine_file(
    source_path: Path,
    quarantine_dir: Path,
    *,
    file_hash: str,
    error_type: str,
    error_message: str,
    frame_audits: list[FrameAudit] | None = None,
    alerts: list[QualityAlert] | None = None,
) -> Path:
    """Copy a failed DLIS file into the dead-letter quarantine zone with a JSON sidecar."""
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    bundle_dir = quarantine_dir / f"{source_path.stem}_{file_hash[:8]}_{stamp}"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    dest_dlis = bundle_dir / source_path.name
    shutil.copy2(source_path, dest_dlis)

    sidecar = {
        "quarantined_at_utc": datetime.now(UTC).isoformat(),
        "source_file_name": source_path.name,
        "source_file_hash": file_hash,
        "error_type": error_type,
        "error_message": error_message,
        "frame_audits": [fa.to_dict() for fa in (frame_audits or [])],
        "quality_alerts": [qa.to_dict() for qa in (alerts or [])],
        "replay_ready": True,
    }
    sidecar_path = bundle_dir / f"{source_path.stem}.error.json"
    sidecar_path.write_text(json.dumps(sidecar, indent=2), encoding="utf-8")

    logger = get_structured_logger()
    emit_azure_monitor_log(
        logger,
        event_type="DLIS_QUARANTINED",
        file_name=source_path.name,
        frame_index=next((f.frame_index for f in (frame_audits or []) if f.status == "ERROR"), -1),
        error_type=error_type,
        severity="ERROR",
        details={"quarantine_bundle": str(bundle_dir), "error_message": error_message},
    )
    return sidecar_path
