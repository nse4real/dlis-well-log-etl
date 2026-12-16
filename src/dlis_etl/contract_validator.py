"""Data contract validator and schema drift detector."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from dlis_etl.dlis_parser import depth_to_meters
from dlis_etl.models import (
    DataContractViolationError,
    ParseResult,
    QualityAlert,
    SchemaDriftError,
)


def _make_alert_id(file_hash: str, channel: str, rule: str, idx: int) -> str:
    raw = f"{file_hash[:12]}|{channel}|{rule}|{idx}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def parse_result_to_dataframes(result: ParseResult) -> dict[str, pd.DataFrame]:
    """Convert ParseResult domain objects into typed pandas DataFrames."""
    well_cols = [
        "well_uwi",
        "well_name",
        "operator",
        "field",
        "location",
        "source_file_name",
        "source_file_hash",
        "logical_file_id",
        "ingested_at_utc",
    ]
    ch_cols = [
        "channel_id",
        "well_uwi",
        "frame_name",
        "channel_name",
        "canonical_name",
        "long_name",
        "unit",
        "start_depth",
        "stop_depth",
        "depth_unit",
        "data_type",
        "dimension",
        "null_value",
        "sample_count",
        "valid_count",
        "completeness_pct",
    ]
    reading_cols = [
        "channel_id",
        "well_uwi",
        "frame_name",
        "measured_depth",
        "value",
        "is_null_sentinel",
    ]

    well_df = pd.DataFrame([w.to_dict() for w in result.well_metadata], columns=well_cols)
    ch_df = pd.DataFrame([c.to_dict() for c in result.log_channels], columns=ch_cols)
    reading_df = pd.DataFrame([r.to_dict() for r in result.log_readings], columns=reading_cols)
    return {
        "well_metadata": well_df,
        "log_channels": ch_df,
        "log_readings": reading_df,
    }


def detect_schema_drift(
    frames: dict[str, pd.DataFrame],
    contract: dict[str, Any],
    *,
    source_file_name: str,
    source_file_hash: str,
) -> list[QualityAlert]:
    """Check outgoing DataFrame column counts and column names against contract baselines."""
    baselines = contract.get("schema_baselines", {})
    alerts: list[QualityAlert] = []
    now_utc = datetime.now(UTC)

    for table_name, baseline in baselines.items():
        if table_name not in frames:
            continue
        df = frames[table_name]
        expected_cols = list(baseline.get("expected_columns", []))
        expected_count = int(baseline.get("expected_column_count", len(expected_cols)))
        actual_cols = list(df.columns)

        if len(actual_cols) != expected_count or actual_cols != expected_cols:
            alert = QualityAlert(
                alert_id=_make_alert_id(source_file_hash, table_name, "SCHEMA_DRIFT", len(alerts)),
                source_file_name=source_file_name,
                source_file_hash=source_file_hash,
                well_uwi="",
                frame_name="",
                channel_name=table_name,
                rule_name="SCHEMA_DRIFT",
                severity="CRITICAL",
                message=(
                    f"Schema drift on '{table_name}': expected {expected_count} columns "
                    f"{expected_cols}, observed {len(actual_cols)} columns {actual_cols}"
                ),
                observed_value=f"{len(actual_cols)} cols",
                expected_rule=f"{expected_count} cols",
                detected_at_utc=now_utc,
            )
            alerts.append(alert)

    return alerts


def validate_contract(
    result: ParseResult,
    contract_path: Path,
    *,
    frames: dict[str, pd.DataFrame] | None = None,
    raise_on_critical: bool = True,
) -> list[QualityAlert]:
    """Validate parsed DLIS output against YAML data contract rules and schema baselines."""
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8")) or {}
    now_utc = datetime.now(UTC)
    alerts: list[QualityAlert] = []
    behavior = contract.get("pipeline_behavior", {})

    if frames is None:
        frames = parse_result_to_dataframes(result)

    drift_alerts = detect_schema_drift(
        frames,
        contract,
        source_file_name=result.source_file_name,
        source_file_hash=result.source_file_hash,
    )
    alerts.extend(drift_alerts)
    if drift_alerts and behavior.get("halt_on_schema_drift", True) and raise_on_critical:
        raise SchemaDriftError(drift_alerts[0].message)

    if behavior.get("require_at_least_one_channel", True) and not result.log_channels:
        alerts.append(
            QualityAlert(
                alert_id=_make_alert_id(result.source_file_hash, "*", "EMPTY_CHANNELS", len(alerts)),
                source_file_name=result.source_file_name,
                source_file_hash=result.source_file_hash,
                well_uwi=result.well_metadata[0].well_uwi if result.well_metadata else "",
                frame_name="",
                channel_name="*",
                rule_name="EMPTY_CHANNELS",
                severity="CRITICAL",
                message="DLIS file produced zero extractable log channels.",
                observed_value="0",
                expected_rule=">= 1 channel",
                detected_at_utc=now_utc,
            )
        )

    depth_rules = contract.get("depth_rules", {})
    min_depth_m = float(depth_rules.get("min_measured_depth_m", -50.0))
    max_depth_m = float(depth_rules.get("max_measured_depth_m", 12000.0))
    channel_specs = contract.get("channels", {})

    # Pre-index readings by channel_id for fast min/max bounds checks
    readings_by_ch: dict[str, list[float]] = {}
    for r in result.log_readings:
        if r.value is not None and not r.is_null_sentinel:
            readings_by_ch.setdefault(r.channel_id, []).append(r.value)

    for ch in result.log_channels:
        # Depth range check (in normalized meters)
        if (
            ch.start_depth is not None
            and ch.stop_depth is not None
            and (ch.start_depth < min_depth_m or ch.stop_depth > max_depth_m)
        ):
            alerts.append(
                QualityAlert(
                    alert_id=_make_alert_id(
                        result.source_file_hash, ch.channel_name, "DEPTH_RANGE", len(alerts)
                    ),
                    source_file_name=result.source_file_name,
                    source_file_hash=result.source_file_hash,
                    well_uwi=ch.well_uwi,
                    frame_name=ch.frame_name,
                    channel_name=ch.channel_name,
                    rule_name="DEPTH_RANGE",
                    severity="CRITICAL",
                    message=(
                        f"Channel '{ch.channel_name}' depth [{ch.start_depth}, {ch.stop_depth}] m "
                        f"exceeds contract bounds [{min_depth_m}, {max_depth_m}] m."
                    ),
                    observed_value=f"[{ch.start_depth}, {ch.stop_depth}]",
                    expected_rule=f"[{min_depth_m}, {max_depth_m}]",
                    detected_at_utc=now_utc,
                )
            )

        spec = channel_specs.get(ch.canonical_name)
        if not spec:
            continue

        allowed_units = [str(u) for u in spec.get("allowed_units", [])]
        if allowed_units and ch.unit not in allowed_units:
            alerts.append(
                QualityAlert(
                    alert_id=_make_alert_id(
                        result.source_file_hash, ch.channel_name, "UNIT_MISMATCH", len(alerts)
                    ),
                    source_file_name=result.source_file_name,
                    source_file_hash=result.source_file_hash,
                    well_uwi=ch.well_uwi,
                    frame_name=ch.frame_name,
                    channel_name=ch.channel_name,
                    rule_name="UNIT_MISMATCH",
                    severity=str(spec.get("severity_on_unit_mismatch", "WARNING")),
                    message=(
                        f"Channel '{ch.channel_name}' ({ch.canonical_name}) unit '{ch.unit}' "
                        f"not in allowed units {allowed_units}."
                    ),
                    observed_value=ch.unit,
                    expected_rule=", ".join(allowed_units),
                    detected_at_utc=now_utc,
                )
            )

        min_comp = float(spec.get("min_completeness_pct", 0.0))
        if ch.completeness_pct < min_comp:
            alerts.append(
                QualityAlert(
                    alert_id=_make_alert_id(
                        result.source_file_hash, ch.channel_name, "COMPLETENESS", len(alerts)
                    ),
                    source_file_name=result.source_file_name,
                    source_file_hash=result.source_file_hash,
                    well_uwi=ch.well_uwi,
                    frame_name=ch.frame_name,
                    channel_name=ch.channel_name,
                    rule_name="COMPLETENESS",
                    severity=str(spec.get("severity_on_completeness_breach", "WARNING")),
                    message=(
                        f"Channel '{ch.channel_name}' completeness {ch.completeness_pct}% "
                        f"< minimum {min_comp}%."
                    ),
                    observed_value=f"{ch.completeness_pct}%",
                    expected_rule=f">= {min_comp}%",
                    detected_at_utc=now_utc,
                )
            )

        vals = readings_by_ch.get(ch.channel_id)
        if vals:
            min_v = spec.get("min_value")
            max_v = spec.get("max_value")
            check_vals = (
                [depth_to_meters(v, ch.unit) for v in vals] if ch.canonical_name == "DEPT" else vals
            )
            obs_min = min(check_vals)
            obs_max = max(check_vals)
            # For DEPT channel, compare in meters (values already normalized in log_readings)
            if (min_v is not None and obs_min < float(min_v)) or (
                max_v is not None and obs_max > float(max_v)
            ):
                alerts.append(
                    QualityAlert(
                        alert_id=_make_alert_id(
                            result.source_file_hash, ch.channel_name, "VALUE_RANGE", len(alerts)
                        ),
                        source_file_name=result.source_file_name,
                        source_file_hash=result.source_file_hash,
                        well_uwi=ch.well_uwi,
                        frame_name=ch.frame_name,
                        channel_name=ch.channel_name,
                        rule_name="VALUE_RANGE",
                        severity=str(spec.get("severity_on_range_breach", "WARNING")),
                        message=(
                            f"Channel '{ch.channel_name}' observed values [{obs_min:.3f}, {obs_max:.3f}] "
                            f"outside contract [{min_v}, {max_v}]."
                        ),
                        observed_value=f"[{obs_min:.3f}, {obs_max:.3f}]",
                        expected_rule=f"[{min_v}, {max_v}]",
                        detected_at_utc=now_utc,
                    )
                )

    critical_alerts = [a for a in alerts if a.severity == "CRITICAL"]
    if (
        critical_alerts
        and behavior.get("halt_on_critical_contract_breach", True)
        and raise_on_critical
    ):
        raise DataContractViolationError(
            f"{len(critical_alerts)} CRITICAL data contract breach(es) detected in "
            f"'{result.source_file_name}': {critical_alerts[0].message}",
            alerts=alerts,
        )

    return alerts
