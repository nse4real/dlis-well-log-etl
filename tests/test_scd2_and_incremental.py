"""Tests for incremental SHA-256 manifest deduplication and SCD Type 2 operator history."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dlis_etl.models import ParseResult
from dlis_etl.scd2_engine import WarehouseEngine


def test_incremental_dedup_skips_same_file_hash(
    synthetic_parse_result: ParseResult, tmp_path: Path
) -> None:
    engine = WarehouseEngine(tmp_path / "warehouse.db")
    first = engine.load_parse_result(synthetic_parse_result, [])
    assert first["skipped"] is False
    assert first["scd2_actions"] == ["INSERT_NEW"]

    second = engine.load_parse_result(synthetic_parse_result, [])
    assert second["skipped"] is True
    assert second["reason"] == "duplicate_file_hash"


def test_scd2_tracks_operator_change_over_time(
    synthetic_parse_result: ParseResult, tmp_path: Path
) -> None:
    engine = WarehouseEngine(tmp_path / "warehouse.db")
    t1 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    t2 = t1 + timedelta(days=30)

    r1 = deepcopy(synthetic_parse_result)
    res1 = engine.load_parse_result(r1, [], effective_time=t1)
    assert res1["scd2_actions"] == ["INSERT_NEW"]

    # New DLIS delivery for same well with new operator & new file hash
    r2 = deepcopy(synthetic_parse_result)
    r2.source_file_hash = "b" * 64
    r2.well_metadata[0].source_file_hash = "b" * 64
    r2.well_metadata[0].operator = "Ithaca Energy"
    for ch in r2.log_channels:
        ch.channel_id = ch.channel_id[:-1] + "9"
    for rd in r2.log_readings:
        rd.channel_id = rd.channel_id[:-1] + "9"

    res2 = engine.load_parse_result(r2, [], effective_time=t2)
    assert res2["scd2_actions"] == ["SCD2_EXPIRE_AND_INSERT"]

    rows = sorted(engine.query_table("well_metadata"), key=lambda x: x["well_sk"])
    assert len(rows) == 2
    assert rows[0]["operator"] == "Faroe Petroleum"
    assert rows[0]["is_current"] == 0
    assert rows[0]["effective_to"] == t2.isoformat()
    assert rows[1]["operator"] == "Ithaca Energy"
    assert rows[1]["is_current"] == 1
    assert rows[1]["effective_to"] is None
