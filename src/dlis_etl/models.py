"""Core domain models and custom exceptions for the DLIS Well Log ETL pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


class DlisEtlError(Exception):
    """Base exception for DLIS ETL pipeline failures."""


class MalformedDlisError(DlisEtlError):
    """Raised when a binary DLIS file or frame cannot be decoded cleanly."""

    def __init__(
        self,
        message: str,
        *,
        file_name: str,
        frame_index: int = -1,
        error_type: str = "MALFORMED_DLIS",
    ) -> None:
        super().__init__(message)
        self.file_name = file_name
        self.frame_index = frame_index
        self.error_type = error_type


class SchemaDriftError(DlisEtlError):
    """Raised when outgoing DataFrame schema deviates from the contract baseline."""


class DataContractViolationError(DlisEtlError):
    """Raised when one or more CRITICAL data contract rules fail."""

    def __init__(self, message: str, alerts: list[QualityAlert]) -> None:
        super().__init__(message)
        self.alerts = alerts


@dataclass(slots=True)
class WellMetadata:
    well_uwi: str
    well_name: str
    operator: str
    field: str
    location: str
    source_file_name: str
    source_file_hash: str
    logical_file_id: str
    ingested_at_utc: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "well_uwi": self.well_uwi,
            "well_name": self.well_name,
            "operator": self.operator,
            "field": self.field,
            "location": self.location,
            "source_file_name": self.source_file_name,
            "source_file_hash": self.source_file_hash,
            "logical_file_id": self.logical_file_id,
            "ingested_at_utc": self.ingested_at_utc.isoformat(),
        }


@dataclass(slots=True)
class LogChannel:
    channel_id: str
    well_uwi: str
    frame_name: str
    channel_name: str
    canonical_name: str
    long_name: str
    unit: str
    start_depth: float | None
    stop_depth: float | None
    depth_unit: str
    data_type: str
    dimension: str
    null_value: float | None
    sample_count: int
    valid_count: int
    completeness_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "well_uwi": self.well_uwi,
            "frame_name": self.frame_name,
            "channel_name": self.channel_name,
            "canonical_name": self.canonical_name,
            "long_name": self.long_name,
            "unit": self.unit,
            "start_depth": self.start_depth,
            "stop_depth": self.stop_depth,
            "depth_unit": self.depth_unit,
            "data_type": self.data_type,
            "dimension": self.dimension,
            "null_value": self.null_value,
            "sample_count": self.sample_count,
            "valid_count": self.valid_count,
            "completeness_pct": self.completeness_pct,
        }


@dataclass(slots=True)
class LogReading:
    channel_id: str
    well_uwi: str
    frame_name: str
    measured_depth: float
    value: float | None
    is_null_sentinel: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "well_uwi": self.well_uwi,
            "frame_name": self.frame_name,
            "measured_depth": self.measured_depth,
            "value": self.value,
            "is_null_sentinel": self.is_null_sentinel,
        }


@dataclass(slots=True)
class QualityAlert:
    alert_id: str
    source_file_name: str
    source_file_hash: str
    well_uwi: str
    frame_name: str
    channel_name: str
    rule_name: str
    severity: str  # "CRITICAL" | "WARNING"
    message: str
    observed_value: str
    expected_rule: str
    detected_at_utc: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "source_file_name": self.source_file_name,
            "source_file_hash": self.source_file_hash,
            "well_uwi": self.well_uwi,
            "frame_name": self.frame_name,
            "channel_name": self.channel_name,
            "rule_name": self.rule_name,
            "severity": self.severity,
            "message": self.message,
            "observed_value": self.observed_value,
            "expected_rule": self.expected_rule,
            "detected_at_utc": self.detected_at_utc.isoformat(),
        }


@dataclass(slots=True)
class FrameAudit:
    file_name: str
    file_hash: str
    logical_file_index: int
    frame_index: int
    frame_name: str
    status: str  # "OK" | "ERROR"
    error_type: str
    error_message: str
    row_count: int
    audited_at_utc: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_name": self.file_name,
            "file_hash": self.file_hash,
            "logical_file_index": self.logical_file_index,
            "frame_index": self.frame_index,
            "frame_name": self.frame_name,
            "status": self.status,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "row_count": self.row_count,
            "audited_at_utc": self.audited_at_utc.isoformat(),
        }


@dataclass(slots=True)
class ParseResult:
    source_file_name: str
    source_file_hash: str
    well_metadata: list[WellMetadata] = field(default_factory=list)
    log_channels: list[LogChannel] = field(default_factory=list)
    log_readings: list[LogReading] = field(default_factory=list)
    frame_audits: list[FrameAudit] = field(default_factory=list)
    has_errors: bool = False
