"""Tests for the Azure Function HTTP worker logic."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from azure_function.function_app import process_dlis_request  # noqa: E402


def test_function_parse_dlis_succeeds(sample_ukcs_dlis: Path) -> None:
    status, body = process_dlis_request({"local_file_path": str(sample_ukcs_dlis)})
    assert status == 200
    assert body["status"] == "SUCCEEDED"
    assert body["well_uwis"] == ["206/05a-3"]
    assert body["channel_count"] == 47
    assert body["reading_count"] == 102627


def test_function_quarantines_malformed_dlis(malformed_dlis: Path) -> None:
    status, body = process_dlis_request({"local_file_path": str(malformed_dlis)})
    assert status == 422
    assert body["status"] == "QUARANTINED_MALFORMED_DLIS"


def test_function_bad_request_without_input() -> None:
    status, body = process_dlis_request({})
    assert status == 400
    assert body["status"] == "BAD_REQUEST"
