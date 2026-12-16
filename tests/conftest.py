"""Shared pytest fixtures for DLIS Well Log ETL unit and integration tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from dlis_etl.models import LogChannel, LogReading, ParseResult, WellMetadata

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
CONTRACT_PATH = ROOT / "contracts" / "well_log_contract.yaml"


@pytest.fixture
def sample_ukcs_dlis() -> Path:
    return FIXTURES_DIR / "206_05a-_3_sample.dlis"


@pytest.fixture
def multi_logical_dlis() -> Path:
    return FIXTURES_DIR / "many_logical_files.dlis"


@pytest.fixture
def malformed_dlis() -> Path:
    return FIXTURES_DIR / "malformed_last_logical_file.dlis"


@pytest.fixture
def contract_file() -> Path:
    return CONTRACT_PATH


@pytest.fixture
def synthetic_parse_result() -> ParseResult:
    now = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
    well = WellMetadata(
        well_uwi="UKCS-206/05a-3",
        well_name="206/05a-3",
        operator="Faroe Petroleum",
        field="Fulla",
        location="Fulla (Producer: Schlumberger)",
        source_file_name="synthetic.dlis",
        source_file_hash="a" * 64,
        logical_file_id="LF-0",
        ingested_at_utc=now,
    )
    ch_dept = LogChannel(
        channel_id="ch_dept_00000001",
        well_uwi="UKCS-206/05a-3",
        frame_name="MAIN",
        channel_name="TDEP",
        canonical_name="DEPT",
        long_name="Measured Depth",
        unit="m",
        start_depth=2100.0,
        stop_depth=2102.0,
        depth_unit="m",
        data_type="2",
        dimension="1",
        null_value=-999.25,
        sample_count=3,
        valid_count=3,
        completeness_pct=100.0,
    )
    ch_gr = LogChannel(
        channel_id="ch_gr_0000000002",
        well_uwi="UKCS-206/05a-3",
        frame_name="MAIN",
        channel_name="GR",
        canonical_name="GR",
        long_name="Gamma Ray",
        unit="gAPI",
        start_depth=2100.0,
        stop_depth=2102.0,
        depth_unit="m",
        data_type="2",
        dimension="1",
        null_value=-999.25,
        sample_count=3,
        valid_count=2,
        completeness_pct=66.67,
    )
    readings = [
        LogReading("ch_dept_00000001", "UKCS-206/05a-3", "MAIN", 2100.0, 2100.0, False),
        LogReading("ch_dept_00000001", "UKCS-206/05a-3", "MAIN", 2101.0, 2101.0, False),
        LogReading("ch_dept_00000001", "UKCS-206/05a-3", "MAIN", 2102.0, 2102.0, False),
        LogReading("ch_gr_0000000002", "UKCS-206/05a-3", "MAIN", 2100.0, 65.4, False),
        LogReading("ch_gr_0000000002", "UKCS-206/05a-3", "MAIN", 2101.0, None, True),
        LogReading("ch_gr_0000000002", "UKCS-206/05a-3", "MAIN", 2102.0, 78.2, False),
    ]
    return ParseResult(
        source_file_name="synthetic.dlis",
        source_file_hash="a" * 64,
        well_metadata=[well],
        log_channels=[ch_dept, ch_gr],
        log_readings=readings,
    )
