"""Integration tests for the CLI entry point."""

from __future__ import annotations

from pathlib import Path

from dlis_etl.cli import main


def test_cli_run_and_inspect_db(
    sample_ukcs_dlis: Path, contract_file: Path, tmp_path: Path
) -> None:
    db_path = tmp_path / "cli.db"
    staging_dir = tmp_path / "staging"
    quarantine_dir = tmp_path / "quarantine"

    rc = main(
        [
            "run",
            str(sample_ukcs_dlis),
            "--contract",
            str(contract_file),
            "--staging-dir",
            str(staging_dir),
            "--quarantine-dir",
            str(quarantine_dir),
            "--db",
            str(db_path),
        ]
    )
    assert rc == 0

    # Second run skips duplicate file hash
    rc_dup = main(
        [
            "run",
            str(sample_ukcs_dlis),
            "--contract",
            str(contract_file),
            "--staging-dir",
            str(staging_dir),
            "--quarantine-dir",
            str(quarantine_dir),
            "--db",
            str(db_path),
        ]
    )
    assert rc_dup == 0

    # Inspect table
    assert main(["inspect-db", "--db", str(db_path), "--table", "well_metadata"]) == 0


def test_cli_quarantines_malformed_file(
    malformed_dlis: Path, contract_file: Path, tmp_path: Path
) -> None:
    rc = main(
        [
            "run",
            str(malformed_dlis),
            "--contract",
            str(contract_file),
            "--staging-dir",
            str(tmp_path / "staging"),
            "--quarantine-dir",
            str(tmp_path / "quarantine"),
            "--db",
            str(tmp_path / "cli.db"),
        ]
    )
    assert rc == 1
    assert list((tmp_path / "quarantine").rglob("*.error.json"))
