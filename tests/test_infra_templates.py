"""Structural validation tests for ARM templates, ADF pipelines, and SQL scripts."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_arm_templates_are_valid_json() -> None:
    arm_files = [
        ROOT / "infra" / "arm" / "azuredeploy.json",
        ROOT / "infra" / "arm" / "azuredeploy.parameters.json",
        ROOT / "infra" / "arm" / "adf" / "adf_arm_template.json",
        ROOT / "infra" / "arm" / "adf" / "pipelines" / "pl_dlis_well_log_etl.json",
        ROOT / "infra" / "arm" / "adf" / "pipelines" / "pl_dlis_quarantine_replay.json",
    ]
    for path in arm_files:
        assert path.exists(), f"Missing template: {path}"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)


def test_adf_pipeline_contains_required_activities() -> None:
    pipeline = json.loads(
        (ROOT / "infra" / "arm" / "adf" / "pipelines" / "pl_dlis_well_log_etl.json").read_text(
            encoding="utf-8"
        )
    )
    top_names = {act["name"] for act in pipeline["properties"]["activities"]}
    assert "PreWarm_Dlis_Azure_Function" in top_names
    assert "Lookup_Ingested_File_Manifest" in top_names
    assert "If_Net_New_DLIS_File" in top_names

    if_act = next(
        a for a in pipeline["properties"]["activities"] if a["name"] == "If_Net_New_DLIS_File"
    )
    inner_names = {a["name"] for a in if_act["typeProperties"]["ifTrueActivities"]}
    assert {
        "Copy_NSTA_HTTP_To_ADLS_Raw",
        "Invoke_Dlis_Parser_And_Contract_Validator",
        "Execute_SCD2_Merge_Well_Metadata",
        "Execute_Load_Channels_And_Readings",
        "Record_Ingested_File_Manifest",
        "Send_LogicApp_Failure_Alert",
    }.issubset(inner_names)


def test_sql_scripts_define_required_tables_and_procs() -> None:
    schema_sql = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")
    for obj in [
        "dbo.well_metadata",
        "dbo.log_channels",
        "dbo.log_readings",
        "dbo.etl_file_manifest",
        "dbo.quality_alerts",
        "dbo.dlis_parse_audit",
    ]:
        assert obj in schema_sql

    procs_sql = (ROOT / "sql" / "02_stored_procedures.sql").read_text(encoding="utf-8")
    assert "dbo.usp_merge_well_metadata_scd2" in procs_sql
    assert "dbo.usp_load_channels_and_readings" in procs_sql
