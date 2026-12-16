"""Execute T-SQL DDL and stored-procedure scripts (splitting on GO batches) against Azure SQL via pymssql."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pymssql

_GO_SPLIT_RE = re.compile(r"^\s*GO\s*$", re.IGNORECASE | re.MULTILINE)


def split_tsql_batches(sql_text: str) -> list[str]:
    """Split a T-SQL script into individual executable batches on standalone GO lines."""
    return [batch.strip() for batch in _GO_SPLIT_RE.split(sql_text) if batch.strip()]


def execute_sql_file(
    *,
    server: str,
    database: str,
    user: str,
    password: str,
    sql_file: Path,
) -> int:
    """Connect to Azure SQL and execute every batch in sql_file."""
    sql_text = sql_file.read_text(encoding="utf-8")
    batches = split_tsql_batches(sql_text)
    with pymssql.connect(
        server=server,
        user=user,
        password=password,
        database=database,
        autocommit=True,
        timeout=30,
    ) as conn, conn.cursor() as cur:
        for batch in batches:
            cur.execute(batch)
    return len(batches)


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply T-SQL DDL files to Azure SQL Database.")
    parser.add_argument("--server", required=True, help="Azure SQL server FQDN")
    parser.add_argument("--database", required=True, help="Azure SQL database name")
    parser.add_argument("--user", required=True, help="SQL admin login")
    parser.add_argument("--password", required=True, help="SQL admin password")
    parser.add_argument("files", nargs="+", type=Path, help="SQL files to execute in order")
    args = parser.parse_args()

    for sql_file in args.files:
        count = execute_sql_file(
            server=args.server,
            database=args.database,
            user=args.user,
            password=args.password,
            sql_file=sql_file,
        )
        print(f"[OK] Executed {count} batch(es) from {sql_file}")


if __name__ == "__main__":
    main()
