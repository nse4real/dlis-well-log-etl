"""CLI entry point for running and verifying the DLIS Well Log ETL pipeline locally."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dlis_etl.contract_validator import validate_contract
from dlis_etl.dlis_parser import compute_file_sha256, parse_dlis_file
from dlis_etl.models import DataContractViolationError, MalformedDlisError, SchemaDriftError
from dlis_etl.parquet_writer import write_staging_parquet
from dlis_etl.quarantine import emit_azure_monitor_log, get_structured_logger, quarantine_file
from dlis_etl.scd2_engine import WarehouseEngine


def run_pipeline(
    input_path: Path,
    *,
    contract_path: Path,
    staging_dir: Path,
    quarantine_dir: Path,
    db_path: Path,
    override_operator: str | None = None,
    max_readings_per_channel: int | None = None,
) -> dict[str, object]:
    """Execute parse -> contract validate -> Parquet staging -> SQLite SCD2 load."""
    logger = get_structured_logger()
    engine = WarehouseEngine(db_path)
    file_hash = compute_file_sha256(input_path)

    if engine.is_file_already_ingested(file_hash) and override_operator is None:
        dup_summary: dict[str, object] = {
            "status": "SKIPPED_DUPLICATE",
            "file": input_path.name,
            "sha256": file_hash,
        }
        emit_azure_monitor_log(
            logger,
            event_type="DLIS_SKIPPED_DUPLICATE",
            file_name=input_path.name,
            details=dup_summary,
        )
        return dup_summary

    try:
        result = parse_dlis_file(
            input_path,
            contract_path=contract_path,
            override_operator=override_operator,
            max_readings_per_channel=max_readings_per_channel,
        )
    except MalformedDlisError as exc:
        sidecar = quarantine_file(
            input_path,
            quarantine_dir,
            file_hash=file_hash,
            error_type=exc.error_type,
            error_message=str(exc),
        )
        return {"status": "QUARANTINED", "error": str(exc), "sidecar": str(sidecar)}

    if result.has_errors:
        engine.record_parse_audits(result)

    try:
        alerts = validate_contract(result, contract_path)
    except (DataContractViolationError, SchemaDriftError) as exc:
        err_alerts = exc.alerts if isinstance(exc, DataContractViolationError) else []
        engine.record_alerts(err_alerts)
        sidecar = quarantine_file(
            input_path,
            quarantine_dir,
            file_hash=file_hash,
            error_type=type(exc).__name__,
            error_message=str(exc),
            frame_audits=result.frame_audits,
            alerts=err_alerts,
        )
        return {"status": "CONTRACT_FAILED", "error": str(exc), "sidecar": str(sidecar)}

    parquet_paths = write_staging_parquet(result, alerts, staging_dir)
    load_summary = engine.load_parse_result(result, alerts)

    summary: dict[str, object] = {
        "status": "SUCCEEDED",
        "file": input_path.name,
        "sha256": file_hash,
        "wells": [w.well_uwi for w in result.well_metadata],
        "parquet_files": {k: str(v) for k, v in parquet_paths.items()},
        "warehouse": load_summary,
    }
    emit_azure_monitor_log(
        logger,
        event_type="DLIS_ETL_SUCCEEDED",
        file_name=input_path.name,
        details=summary,
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DLIS Well Log ETL Pipeline CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the ETL pipeline on a DLIS file")
    run_p.add_argument("input", type=Path, help="Path to binary .dlis file")
    run_p.add_argument("--contract", type=Path, default=Path("contracts/well_log_contract.yaml"))
    run_p.add_argument("--staging-dir", type=Path, default=Path("data/staging"))
    run_p.add_argument("--quarantine-dir", type=Path, default=Path("data/quarantine"))
    run_p.add_argument("--db", type=Path, default=Path("data/dlis_etl.db"))
    run_p.add_argument("--operator", type=str, default=None, help="Override operator (SCD2 demo)")
    run_p.add_argument("--max-readings", type=int, default=None)

    inspect_p = sub.add_parser("inspect-db", help="Print table snapshots from local warehouse DB")
    inspect_p.add_argument("--db", type=Path, default=Path("data/dlis_etl.db"))
    inspect_p.add_argument("--table", type=str, default="well_metadata")
    inspect_p.add_argument("--limit", type=int, default=20)

    args = parser.parse_args(argv)
    if args.command == "run":
        out = run_pipeline(
            args.input,
            contract_path=args.contract,
            staging_dir=args.staging_dir,
            quarantine_dir=args.quarantine_dir,
            db_path=args.db,
            override_operator=args.operator,
            max_readings_per_channel=args.max_readings,
        )
        print(json.dumps(out, indent=2))
        return 0 if out["status"] in ("SUCCEEDED", "SKIPPED_DUPLICATE") else 1

    if args.command == "inspect-db":
        engine = WarehouseEngine(args.db)
        rows = engine.query_table(args.table, limit=args.limit)
        print(json.dumps(rows, indent=2))
        return 0

    return 1
