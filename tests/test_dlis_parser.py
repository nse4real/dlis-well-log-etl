"""Unit tests for binary DLIS parsing, depth conversion, and malformed file quarantine."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dlis_etl.dlis_parser import depth_to_meters, parse_dlis_file
from dlis_etl.models import MalformedDlisError
from dlis_etl.quarantine import quarantine_file


def test_parse_real_ukcs_dlis(sample_ukcs_dlis: Path, contract_file: Path) -> None:
    result = parse_dlis_file(sample_ukcs_dlis, contract_path=contract_file)
    assert len(result.well_metadata) == 1
    well = result.well_metadata[0]
    assert well.well_name == "206/05a-3"
    assert well.operator == "Faroe Petroleum"
    assert well.field == "Fulla"
    assert len(result.log_channels) == 47
    assert len(result.log_readings) == 102627
    assert not result.has_errors

    # Verify 0.1 in depth normalization to meters (approx 2165.62m .. 2268.99m)
    tdep_800t = [c for c in result.log_channels if c.frame_name == "800T" and c.channel_name == "TDEP"]
    assert len(tdep_800t) == 1
    assert tdep_800t[0].canonical_name == "DEPT"
    assert tdep_800t[0].start_depth is not None
    assert 2160.0 < tdep_800t[0].start_depth < 2170.0
    assert tdep_800t[0].stop_depth is not None
    assert 2265.0 < tdep_800t[0].stop_depth < 2275.0


def test_depth_to_meters_conversions() -> None:
    assert depth_to_meters(1000.0, "0.1 in") == pytest.approx(2.54)
    assert depth_to_meters(100.0, "ft") == pytest.approx(30.48)
    assert depth_to_meters(2500.0, "m") == pytest.approx(2500.0)


def test_malformed_dlis_raises_and_quarantines(
    malformed_dlis: Path, tmp_path: Path
) -> None:
    with pytest.raises(MalformedDlisError) as exc_info:
        parse_dlis_file(malformed_dlis)

    assert exc_info.value.file_name == malformed_dlis.name
    sidecar = quarantine_file(
        malformed_dlis,
        tmp_path / "quarantine",
        file_hash="deadbeef" * 8,
        error_type=exc_info.value.error_type,
        error_message=str(exc_info.value),
    )
    assert sidecar.exists()
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    assert payload["replay_ready"] is True
    assert payload["source_file_name"] == malformed_dlis.name
