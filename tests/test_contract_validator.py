"""Tests for YAML Data Contract validation and Schema Drift detection."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from dlis_etl.contract_validator import parse_result_to_dataframes, validate_contract
from dlis_etl.models import DataContractViolationError, ParseResult, SchemaDriftError


def test_valid_synthetic_result_passes_contract(
    synthetic_parse_result: ParseResult, contract_file: Path
) -> None:
    alerts = validate_contract(synthetic_parse_result, contract_file)
    assert alerts == []


def test_schema_drift_halts_pipeline(
    synthetic_parse_result: ParseResult, contract_file: Path
) -> None:
    frames = parse_result_to_dataframes(synthetic_parse_result)
    # Inject unexpected column drift
    frames["well_metadata"] = pd.concat(
        [frames["well_metadata"], pd.Series(["extra"], index=[0], name="unexpected_col")],
        axis=1,
    )
    with pytest.raises(SchemaDriftError, match="Schema drift on 'well_metadata'"):
        validate_contract(synthetic_parse_result, contract_file, frames=frames)


def test_depth_out_of_range_triggers_critical_contract_breach(
    synthetic_parse_result: ParseResult, contract_file: Path
) -> None:
    synthetic_parse_result.log_channels[0].stop_depth = 25000.0  # > 12,000m max
    with pytest.raises(DataContractViolationError) as exc_info:
        validate_contract(synthetic_parse_result, contract_file)

    assert any(a.rule_name == "DEPTH_RANGE" and a.severity == "CRITICAL" for a in exc_info.value.alerts)


def test_unit_mismatch_logs_warning_without_halting(
    synthetic_parse_result: ParseResult, contract_file: Path
) -> None:
    synthetic_parse_result.log_channels[1].unit = "UNKNOWN_UNIT"
    alerts = validate_contract(synthetic_parse_result, contract_file)
    assert len(alerts) == 1
    assert alerts[0].rule_name == "UNIT_MISMATCH"
    assert alerts[0].severity == "WARNING"
