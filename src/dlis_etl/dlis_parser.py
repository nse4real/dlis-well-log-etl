"""Binary RP66 v1 DLIS parser built on Equinor's dlisio library."""

from __future__ import annotations

import hashlib
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from dlisio import dlis

from dlis_etl.models import (
    FrameAudit,
    LogChannel,
    LogReading,
    MalformedDlisError,
    ParseResult,
    WellMetadata,
)

DEFAULT_NULL_SENTINELS = frozenset({-999.25, -999.0, -9999.25})
DEPTH_CHANNEL_CANDIDATES = ("TDEP", "DEPT", "DEPTH", "MD")

_DEPTH_UNIT_TO_METERS: dict[str, float] = {
    "m": 1.0,
    "meter": 1.0,
    "meters": 1.0,
    "ft": 0.3048,
    "feet": 0.3048,
    "0.1 in": 0.00254,
    "0.1in": 0.00254,
    "in": 0.0254,
    "inch": 0.0254,
    "cm": 0.01,
    "mm": 0.001,
    "": 1.0,
}


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest for incremental ingestion deduplication."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def depth_to_meters(value: float, unit: str) -> float:
    """Convert a depth measurement in native DLIS units (e.g., '0.1 in', 'ft') to meters."""
    factor = _DEPTH_UNIT_TO_METERS.get(unit.strip().lower(), 1.0)
    return float(value) * factor


def load_alias_map(contract_path: Path | None) -> dict[str, str]:
    """Build an uppercase mnemonic -> canonical PWLS channel name lookup from YAML."""
    if contract_path is None or not contract_path.exists():
        return {}
    raw = yaml.safe_load(contract_path.read_text(encoding="utf-8")) or {}
    alias_map: dict[str, str] = {}
    for canonical, spec in raw.get("channels", {}).items():
        alias_map[canonical.upper()] = canonical
        for alias in spec.get("aliases", []):
            alias_map[str(alias).upper()] = canonical
    return alias_map


def _safe_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, (list, tuple)):
        joined = ", ".join(str(v).strip() for v in value if str(v).strip())
        return joined or default
    text = str(value).strip()
    return text or default


def _is_null_value(val: float, extra_null: float | None = None) -> bool:
    if math.isnan(val) or math.isinf(val):
        return True
    if val in DEFAULT_NULL_SENTINELS:
        return True
    return bool(extra_null is not None and math.isclose(val, extra_null, rel_tol=1e-6, abs_tol=1e-6))


def _select_depth_channel(frame: Any) -> tuple[str | None, str]:
    """Return (depth_channel_name, depth_unit) preferring wireline depth over time index."""
    channels_by_upper = {ch.name.upper(): ch for ch in frame.channels}
    for candidate in DEPTH_CHANNEL_CANDIDATES:
        if candidate in channels_by_upper:
            ch = channels_by_upper[candidate]
            return ch.name, _safe_str(ch.units)
    if getattr(frame, "index", None):
        idx_name = str(frame.index)
        idx_ch = channels_by_upper.get(idx_name.upper())
        return idx_name, _safe_str(idx_ch.units) if idx_ch is not None else ""
    if frame.channels:
        first = frame.channels[0]
        return first.name, _safe_str(first.units)
    return None, ""


def _extract_well_metadata(
    logical_file: Any,
    *,
    file_name: str,
    file_hash: str,
    lf_index: int,
    override_well_uwi: str | None = None,
    override_operator: str | None = None,
    override_field: str | None = None,
    ingested_at: datetime,
) -> WellMetadata:
    origins = list(getattr(logical_file, "origins", []) or [])
    origin = origins[0] if origins else None

    well_name = _safe_str(getattr(origin, "well_name", None), default=Path(file_name).stem)
    well_id = _safe_str(getattr(origin, "well_id", None))
    well_uwi = override_well_uwi or well_id or well_name
    operator = override_operator or _safe_str(getattr(origin, "company", None), default="UNKNOWN")
    field = override_field or _safe_str(getattr(origin, "field_name", None), default="UNKNOWN")
    producer = _safe_str(getattr(origin, "producer_name", None), default="UNKNOWN")
    area = _safe_str(getattr(origin, "field_name", None), default="UKCS")
    location = f"{area} (Producer: {producer})"

    fileheader = getattr(logical_file, "fileheader", None)
    lf_id = _safe_str(getattr(fileheader, "id", None), default=f"LF-{lf_index}")

    return WellMetadata(
        well_uwi=well_uwi,
        well_name=well_name,
        operator=operator,
        field=field,
        location=location,
        source_file_name=file_name,
        source_file_hash=file_hash,
        logical_file_id=lf_id,
        ingested_at_utc=ingested_at,
    )


def _make_channel_id(well_uwi: str, frame_name: str, channel_name: str, file_hash: str) -> str:
    raw = f"{well_uwi}|{frame_name}|{channel_name}|{file_hash[:12]}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def parse_dlis_file(
    file_path: Path,
    *,
    contract_path: Path | None = None,
    override_well_uwi: str | None = None,
    override_operator: str | None = None,
    override_field: str | None = None,
    max_readings_per_channel: int | None = None,
) -> ParseResult:
    """Parse a binary RP66 v1 DLIS file into structured metadata, channels, and readings.

    Raises MalformedDlisError if the DLIS physical container or logical indexing fails.
    Frame-level decoding errors are captured in ParseResult.frame_audits and mark
    ParseResult.has_errors = True for quarantine handling.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"DLIS file not found: {path}")

    file_hash = compute_file_sha256(path)
    file_name = path.name
    now_utc = datetime.now(UTC)
    alias_map = load_alias_map(contract_path)

    result = ParseResult(source_file_name=file_name, source_file_hash=file_hash)

    try:
        logical_files = dlis.load(str(path))
    except Exception as exc:
        raise MalformedDlisError(
            f"Failed to load DLIS binary '{file_name}': {exc}",
            file_name=file_name,
            frame_index=-1,
            error_type=type(exc).__name__,
        ) from exc

    try:
        seen_uwis: set[str] = set()
        for lf_idx, lf in enumerate(logical_files):
            meta = _extract_well_metadata(
                lf,
                file_name=file_name,
                file_hash=file_hash,
                lf_index=lf_idx,
                override_well_uwi=override_well_uwi,
                override_operator=override_operator,
                override_field=override_field,
                ingested_at=now_utc,
            )
            if meta.well_uwi not in seen_uwis:
                result.well_metadata.append(meta)
                seen_uwis.add(meta.well_uwi)

            for frame_idx, frame in enumerate(lf.frames):
                frame_name = _safe_str(getattr(frame, "name", None), default=f"FRAME_{frame_idx}")
                try:
                    curves = frame.curves()
                except Exception as exc:
                    result.has_errors = True
                    result.frame_audits.append(
                        FrameAudit(
                            file_name=file_name,
                            file_hash=file_hash,
                            logical_file_index=lf_idx,
                            frame_index=frame_idx,
                            frame_name=frame_name,
                            status="ERROR",
                            error_type=type(exc).__name__,
                            error_message=str(exc),
                            row_count=0,
                            audited_at_utc=now_utc,
                        )
                    )
                    continue

                row_count = int(len(curves))
                result.frame_audits.append(
                    FrameAudit(
                        file_name=file_name,
                        file_hash=file_hash,
                        logical_file_index=lf_idx,
                        frame_index=frame_idx,
                        frame_name=frame_name,
                        status="OK",
                        error_type="",
                        error_message="",
                        row_count=row_count,
                        audited_at_utc=now_utc,
                    )
                )

                depth_col, depth_unit = _select_depth_channel(frame)
                if depth_col is not None and depth_col in curves.dtype.names:
                    raw_depths = np.asarray(curves[depth_col], dtype=np.float64)
                    depths_m = np.array(
                        [depth_to_meters(float(d), depth_unit) for d in raw_depths],
                        dtype=np.float64,
                    )
                else:
                    depths_m = np.arange(row_count, dtype=np.float64)

                for ch in frame.channels:
                    ch_name = _safe_str(ch.name)
                    ch_unit = _safe_str(ch.units)
                    canonical = alias_map.get(ch_name.upper(), ch_name.upper())
                    long_name = _safe_str(getattr(ch, "long_name", None))
                    dim_str = "x".join(str(d) for d in (getattr(ch, "dimension", None) or [1]))
                    dtype_str = str(getattr(ch, "reprc", ""))
                    ch_id = _make_channel_id(meta.well_uwi, frame_name, ch_name, file_hash)

                    raw_null = getattr(ch, "null_value", None)
                    null_val = float(raw_null) if isinstance(raw_null, (int, float)) else None

                    if ch_name not in curves.dtype.names:
                        continue

                    arr = np.asarray(curves[ch_name])
                    is_scalar = arr.ndim == 1
                    total_samples = int(arr.shape[0]) if arr.ndim >= 1 else 0

                    valid_depths: list[float] = []
                    valid_count = 0

                    limit = (
                        min(total_samples, max_readings_per_channel)
                        if max_readings_per_channel is not None
                        else total_samples
                    )

                    if is_scalar and np.issubdtype(arr.dtype, np.number):
                        numeric_arr = arr.astype(np.float64, copy=False)
                        for idx in range(total_samples):
                            md = float(depths_m[idx])
                            val = float(numeric_arr[idx])
                            is_null = _is_null_value(val, null_val)
                            if not is_null:
                                valid_count += 1
                            if not math.isnan(md) and not math.isinf(md):
                                valid_depths.append(md)
                            if idx < limit:
                                result.log_readings.append(
                                    LogReading(
                                        channel_id=ch_id,
                                        well_uwi=meta.well_uwi,
                                        frame_name=frame_name,
                                        measured_depth=round(md, 4),
                                        value=None if is_null else val,
                                        is_null_sentinel=is_null,
                                    )
                                )
                    else:
                        # Multi-dimensional waveform or non-numeric channel: catalog metadata cleanly
                        valid_count = total_samples
                        valid_depths = [
                            float(d) for d in depths_m if not math.isnan(d) and not math.isinf(d)
                        ]

                    start_depth = round(min(valid_depths), 4) if valid_depths else None
                    stop_depth = round(max(valid_depths), 4) if valid_depths else None
                    completeness = (
                        round((valid_count / total_samples) * 100.0, 2) if total_samples > 0 else 0.0
                    )

                    result.log_channels.append(
                        LogChannel(
                            channel_id=ch_id,
                            well_uwi=meta.well_uwi,
                            frame_name=frame_name,
                            channel_name=ch_name,
                            canonical_name=canonical,
                            long_name=long_name,
                            unit=ch_unit,
                            start_depth=start_depth,
                            stop_depth=stop_depth,
                            depth_unit="m" if depth_unit else "",
                            data_type=dtype_str,
                            dimension=dim_str,
                            null_value=null_val,
                            sample_count=total_samples,
                            valid_count=valid_count,
                            completeness_pct=completeness,
                        )
                    )
    finally:
        logical_files.close()

    return result
