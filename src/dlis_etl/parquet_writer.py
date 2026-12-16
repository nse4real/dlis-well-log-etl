"""PyArrow Parquet staging writer with strict schema enforcement."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from dlis_etl.contract_validator import parse_result_to_dataframes
from dlis_etl.models import ParseResult, QualityAlert

WELL_METADATA_SCHEMA = pa.schema(
    [
        ("well_uwi", pa.string()),
        ("well_name", pa.string()),
        ("operator", pa.string()),
        ("field", pa.string()),
        ("location", pa.string()),
        ("source_file_name", pa.string()),
        ("source_file_hash", pa.string()),
        ("logical_file_id", pa.string()),
        ("ingested_at_utc", pa.string()),
    ]
)

LOG_CHANNELS_SCHEMA = pa.schema(
    [
        ("channel_id", pa.string()),
        ("well_uwi", pa.string()),
        ("frame_name", pa.string()),
        ("channel_name", pa.string()),
        ("canonical_name", pa.string()),
        ("long_name", pa.string()),
        ("unit", pa.string()),
        ("start_depth", pa.float64()),
        ("stop_depth", pa.float64()),
        ("depth_unit", pa.string()),
        ("data_type", pa.string()),
        ("dimension", pa.string()),
        ("null_value", pa.float64()),
        ("sample_count", pa.int64()),
        ("valid_count", pa.int64()),
        ("completeness_pct", pa.float64()),
    ]
)

LOG_READINGS_SCHEMA = pa.schema(
    [
        ("channel_id", pa.string()),
        ("well_uwi", pa.string()),
        ("frame_name", pa.string()),
        ("measured_depth", pa.float64()),
        ("value", pa.float64()),
        ("is_null_sentinel", pa.bool_()),
    ]
)

QUALITY_ALERTS_SCHEMA = pa.schema(
    [
        ("alert_id", pa.string()),
        ("source_file_name", pa.string()),
        ("source_file_hash", pa.string()),
        ("well_uwi", pa.string()),
        ("frame_name", pa.string()),
        ("channel_name", pa.string()),
        ("rule_name", pa.string()),
        ("severity", pa.string()),
        ("message", pa.string()),
        ("observed_value", pa.string()),
        ("expected_rule", pa.string()),
        ("detected_at_utc", pa.string()),
    ]
)

PARSE_AUDIT_SCHEMA = pa.schema(
    [
        ("file_name", pa.string()),
        ("file_hash", pa.string()),
        ("logical_file_index", pa.int64()),
        ("frame_index", pa.int64()),
        ("frame_name", pa.string()),
        ("status", pa.string()),
        ("error_type", pa.string()),
        ("error_message", pa.string()),
        ("row_count", pa.int64()),
        ("audited_at_utc", pa.string()),
    ]
)


def _write_df_with_schema(df: pd.DataFrame, schema: pa.Schema, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if df.empty:
        empty_arrays = [pa.array([], type=field.type) for field in schema]
        table = pa.Table.from_arrays(empty_arrays, schema=schema)
    else:
        table = pa.Table.from_pandas(df, schema=schema, preserve_index=False)
    pq.write_table(
        table,
        out_path,
        compression="snappy",
        version="1.0",
        use_dictionary=False,
    )
    return out_path


def write_staging_parquet(
    result: ParseResult,
    alerts: list[QualityAlert],
    staging_dir: Path,
) -> dict[str, Path]:
    """Write all staging Parquet tables with explicit PyArrow schemas."""
    dfs = parse_result_to_dataframes(result)
    alert_cols = [field.name for field in QUALITY_ALERTS_SCHEMA]
    audit_cols = [field.name for field in PARSE_AUDIT_SCHEMA]

    alerts_df = pd.DataFrame([a.to_dict() for a in alerts], columns=alert_cols)
    audits_df = pd.DataFrame([f.to_dict() for f in result.frame_audits], columns=audit_cols)

    stem = Path(result.source_file_name).stem
    run_dir = staging_dir / f"{stem}_{result.source_file_hash[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    dfs["well_metadata"].to_csv(run_dir / "well_metadata.csv", index=False)

    return {
        "well_metadata": _write_df_with_schema(
            dfs["well_metadata"], WELL_METADATA_SCHEMA, run_dir / "well_metadata.parquet"
        ),
        "log_channels": _write_df_with_schema(
            dfs["log_channels"], LOG_CHANNELS_SCHEMA, run_dir / "log_channels.parquet"
        ),
        "log_readings": _write_df_with_schema(
            dfs["log_readings"], LOG_READINGS_SCHEMA, run_dir / "log_readings.parquet"
        ),
        "quality_alerts": _write_df_with_schema(
            alerts_df, QUALITY_ALERTS_SCHEMA, run_dir / "quality_alerts.parquet"
        ),
        "parse_audit": _write_df_with_schema(
            audits_df, PARSE_AUDIT_SCHEMA, run_dir / "parse_audit.parquet"
        ),
    }
