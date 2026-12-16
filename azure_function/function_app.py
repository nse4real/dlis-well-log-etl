"""Azure Functions v2 HTTP worker invoked by Azure Data Factory for DLIS parsing & validation."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import azure.functions as func

from dlis_etl.contract_validator import validate_contract
from dlis_etl.dlis_parser import compute_file_sha256, parse_dlis_file
from dlis_etl.models import DataContractViolationError, MalformedDlisError, SchemaDriftError
from dlis_etl.parquet_writer import write_staging_parquet
from dlis_etl.quarantine import emit_azure_monitor_log, get_structured_logger, quarantine_file

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

_PACKAGED_CONTRACT = Path(__file__).resolve().parent / "contracts" / "well_log_contract.yaml"
_REPO_CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "well_log_contract.yaml"
DEFAULT_CONTRACT_PATH = _PACKAGED_CONTRACT if _PACKAGED_CONTRACT.exists() else _REPO_CONTRACT


def _download_from_adls(container: str, blob_path: str, dest: Path) -> None:
    """Download raw DLIS bytes from Azure Data Lake Storage Gen2 using connection string."""
    from azure.storage.filedatalake import DataLakeServiceClient

    conn_str = os.environ["ADLS_CONNECTION_STRING"]
    service = DataLakeServiceClient.from_connection_string(conn_str)
    fs_client = service.get_file_system_client(container)
    file_client = fs_client.get_file_client(blob_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as fh:
        download = file_client.download_file()
        download.readinto(fh)


def _upload_directory_to_adls(local_dir: Path, container: str, remote_prefix: str) -> list[str]:
    """Upload staging Parquet or quarantine artifacts back to ADLS Gen2."""
    from azure.storage.filedatalake import DataLakeServiceClient

    conn_str = os.environ["ADLS_CONNECTION_STRING"]
    service = DataLakeServiceClient.from_connection_string(conn_str)
    fs_client = service.get_file_system_client(container)
    uploaded: list[str] = []
    for item in local_dir.rglob("*"):
        if not item.is_file():
            continue
        rel = item.relative_to(local_dir).as_posix()
        remote_path = f"{remote_prefix.rstrip('/')}/{rel}"
        file_client = fs_client.get_file_client(remote_path)
        with item.open("rb") as fh:
            file_client.upload_data(fh.read(), overwrite=True)
        uploaded.append(remote_path)
    return uploaded


def process_dlis_request(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Core request handler testable directly without Azure Functions host."""
    logger = get_structured_logger("dlis_function")
    local_file_arg = payload.get("local_file_path")
    source_container = payload.get("raw_container", "raw")
    source_blob = payload.get("raw_blob_path", "")
    staging_container = payload.get("staging_container", "staging")
    quarantine_container = payload.get("quarantine_container", "quarantine")
    contract_path = Path(payload.get("contract_path", str(DEFAULT_CONTRACT_PATH)))
    use_adls = bool(os.environ.get("ADLS_CONNECTION_STRING")) and not local_file_arg

    with tempfile.TemporaryDirectory(prefix="dlis_fn_") as tmp:
        tmp_path = Path(tmp)
        if local_file_arg:
            input_path = Path(local_file_arg)
            if not input_path.exists():
                return 400, {"status": "BAD_REQUEST", "error": f"File not found: {input_path}"}
        elif source_blob:
            input_path = tmp_path / "raw" / Path(source_blob).name
            _download_from_adls(source_container, source_blob, input_path)
        else:
            return 400, {
                "status": "BAD_REQUEST",
                "error": "Provide either 'raw_blob_path' or 'local_file_path'.",
            }

        file_hash = compute_file_sha256(input_path)
        quarantine_dir = tmp_path / "quarantine"
        staging_dir = tmp_path / "staging"

        try:
            result = parse_dlis_file(input_path, contract_path=contract_path)
        except MalformedDlisError as exc:
            quarantine_file(
                input_path,
                quarantine_dir,
                file_hash=file_hash,
                error_type=exc.error_type,
                error_message=str(exc),
            )
            if use_adls:
                _upload_directory_to_adls(
                    quarantine_dir, quarantine_container, f"failed/{file_hash[:12]}"
                )
            return 422, {
                "status": "QUARANTINED_MALFORMED_DLIS",
                "file_name": input_path.name,
                "file_hash": file_hash,
                "error_type": exc.error_type,
                "error_message": str(exc),
            }

        try:
            alerts = validate_contract(result, contract_path)
        except (DataContractViolationError, SchemaDriftError) as exc:
            err_alerts = exc.alerts if isinstance(exc, DataContractViolationError) else []
            quarantine_file(
                input_path,
                quarantine_dir,
                file_hash=file_hash,
                error_type=type(exc).__name__,
                error_message=str(exc),
                frame_audits=result.frame_audits,
                alerts=err_alerts,
            )
            if use_adls:
                _upload_directory_to_adls(
                    quarantine_dir, quarantine_container, f"contract_breach/{file_hash[:12]}"
                )
            return 422, {
                "status": "CONTRACT_VIOLATION",
                "file_name": input_path.name,
                "file_hash": file_hash,
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "alert_count": len(err_alerts),
            }

        parquet_paths = write_staging_parquet(result, alerts, staging_dir)
        remote_prefix = f"{Path(input_path.name).stem}_{file_hash[:8]}"
        uploaded_paths: list[str] = []
        if use_adls:
            run_dir = next(iter(parquet_paths.values())).parent
            uploaded_paths = _upload_directory_to_adls(run_dir, staging_container, remote_prefix)

        response_body = {
            "status": "SUCCEEDED",
            "file_name": input_path.name,
            "file_hash": file_hash,
            "staging_prefix": remote_prefix,
            "well_uwis": [w.well_uwi for w in result.well_metadata],
            "channel_count": len(result.log_channels),
            "reading_count": len(result.log_readings),
            "warning_alert_count": len(alerts),
            "parquet_files": uploaded_paths or [str(p) for p in parquet_paths.values()],
        }
        emit_azure_monitor_log(
            logger,
            event_type="AZURE_FUNCTION_PARSE_SUCCEEDED",
            file_name=input_path.name,
            details=response_body,
        )
        return 200, response_body


@app.route(route="health_warmup", methods=["GET"])
def health_warmup(req: func.HttpRequest) -> func.HttpResponse:
    """Pre-warm endpoint called by ADF before ForEach loops to mitigate cold-start latency."""
    return func.HttpResponse(
        json.dumps({"status": "warm", "service": "dlis-well-log-parser", "dlisio": "ready"}),
        status_code=200,
        mimetype="application/json",
    )


@app.route(route="parse_dlis", methods=["POST"])
def parse_dlis_http(req: func.HttpRequest) -> func.HttpResponse:
    """HTTP trigger invoked by Azure Data Factory to parse DLIS files into Parquet staging."""
    try:
        payload = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"status": "BAD_REQUEST", "error": "Invalid JSON body."}),
            status_code=400,
            mimetype="application/json",
        )

    status_code, body = process_dlis_request(payload)
    return func.HttpResponse(
        json.dumps(body),
        status_code=status_code,
        mimetype="application/json",
    )
