"""Tests for PyArrow Parquet staging writer and schema enforcement."""

from __future__ import annotations

from pathlib import Path

import pyarrow.parquet as pq

from dlis_etl.models import ParseResult
from dlis_etl.parquet_writer import (
    LOG_CHANNELS_SCHEMA,
    LOG_READINGS_SCHEMA,
    WELL_METADATA_SCHEMA,
    write_staging_parquet,
)


def test_write_staging_parquet_enforces_schemas(
    synthetic_parse_result: ParseResult, tmp_path: Path
) -> None:
    paths = write_staging_parquet(synthetic_parse_result, [], tmp_path / "staging")
    assert set(paths.keys()) == {
        "well_metadata",
        "log_channels",
        "log_readings",
        "quality_alerts",
        "parse_audit",
    }
    for p in paths.values():
        assert p.exists()

    assert pq.read_table(paths["well_metadata"]).schema.names == WELL_METADATA_SCHEMA.names
    assert pq.read_table(paths["log_channels"]).schema.names == LOG_CHANNELS_SCHEMA.names
    assert pq.read_table(paths["log_readings"]).schema.names == LOG_READINGS_SCHEMA.names
    assert pq.read_table(paths["log_readings"]).num_rows == 6
