"""Local SQLite warehouse engine mirroring Azure SQL SCD Type 2 and manifest tables."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dlis_etl.models import ParseResult, QualityAlert

_SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS etl_file_manifest (
    source_file_hash TEXT PRIMARY KEY,
    source_file_name TEXT NOT NULL,
    well_uwi TEXT NOT NULL,
    status TEXT NOT NULL,
    ingested_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS well_metadata (
    well_sk INTEGER PRIMARY KEY AUTOINCREMENT,
    well_uwi TEXT NOT NULL,
    well_name TEXT NOT NULL,
    operator TEXT NOT NULL,
    field TEXT NOT NULL,
    location TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    is_current INTEGER NOT NULL DEFAULT 1,
    record_hash TEXT NOT NULL,
    source_file_hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_well_metadata_uwi_current
    ON well_metadata (well_uwi, is_current);

CREATE TABLE IF NOT EXISTS log_channels (
    channel_sk INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT NOT NULL,
    well_sk INTEGER NOT NULL,
    well_uwi TEXT NOT NULL,
    frame_name TEXT NOT NULL,
    channel_name TEXT NOT NULL,
    canonical_name TEXT NOT NULL,
    long_name TEXT NOT NULL,
    unit TEXT NOT NULL,
    start_depth REAL,
    stop_depth REAL,
    depth_unit TEXT NOT NULL,
    data_type TEXT NOT NULL,
    dimension TEXT NOT NULL,
    null_value REAL,
    sample_count INTEGER NOT NULL,
    valid_count INTEGER NOT NULL,
    completeness_pct REAL NOT NULL,
    FOREIGN KEY (well_sk) REFERENCES well_metadata (well_sk)
);

CREATE TABLE IF NOT EXISTS log_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_sk INTEGER NOT NULL,
    channel_id TEXT NOT NULL,
    measured_depth REAL NOT NULL,
    value REAL,
    is_null_sentinel INTEGER NOT NULL,
    FOREIGN KEY (channel_sk) REFERENCES log_channels (channel_sk)
);

CREATE INDEX IF NOT EXISTS ix_log_readings_channel_depth
    ON log_readings (channel_sk, measured_depth);

CREATE TABLE IF NOT EXISTS quality_alerts (
    alert_id TEXT PRIMARY KEY,
    source_file_name TEXT NOT NULL,
    source_file_hash TEXT NOT NULL,
    well_uwi TEXT NOT NULL,
    frame_name TEXT NOT NULL,
    channel_name TEXT NOT NULL,
    rule_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    observed_value TEXT NOT NULL,
    expected_rule TEXT NOT NULL,
    detected_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dlis_parse_audit (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    logical_file_index INTEGER NOT NULL,
    frame_index INTEGER NOT NULL,
    frame_name TEXT NOT NULL,
    status TEXT NOT NULL,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    audited_at_utc TEXT NOT NULL
);
"""


def _compute_well_record_hash(well_name: str, operator: str, field: str, location: str) -> str:
    raw = f"{well_name}|{operator}|{field}|{location}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class WarehouseEngine:
    """SQLite warehouse mirroring Azure SQL DDL, incremental manifest, and SCD Type 2."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SQLITE_DDL)

    def is_file_already_ingested(self, source_file_hash: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM etl_file_manifest WHERE source_file_hash = ? AND status = 'SUCCEEDED'",
                (source_file_hash,),
            ).fetchone()
            return row is not None

    def record_alerts(self, alerts: list[QualityAlert]) -> None:
        if not alerts:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO quality_alerts (
                    alert_id, source_file_name, source_file_hash, well_uwi, frame_name,
                    channel_name, rule_name, severity, message, observed_value,
                    expected_rule, detected_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        a.alert_id,
                        a.source_file_name,
                        a.source_file_hash,
                        a.well_uwi,
                        a.frame_name,
                        a.channel_name,
                        a.rule_name,
                        a.severity,
                        a.message,
                        a.observed_value,
                        a.expected_rule,
                        a.detected_at_utc.isoformat(),
                    )
                    for a in alerts
                ],
            )

    def record_parse_audits(self, result: ParseResult) -> None:
        if not result.frame_audits:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO dlis_parse_audit (
                    file_name, file_hash, logical_file_index, frame_index, frame_name,
                    status, error_type, error_message, row_count, audited_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        f.file_name,
                        f.file_hash,
                        f.logical_file_index,
                        f.frame_index,
                        f.frame_name,
                        f.status,
                        f.error_type,
                        f.error_message,
                        f.row_count,
                        f.audited_at_utc.isoformat(),
                    )
                    for f in result.frame_audits
                ],
            )

    def load_parse_result(
        self,
        result: ParseResult,
        alerts: list[QualityAlert],
        *,
        effective_time: datetime | None = None,
    ) -> dict[str, Any]:
        """Execute incremental check + SCD Type 2 merge + channel/reading load."""
        if self.is_file_already_ingested(result.source_file_hash):
            return {"skipped": True, "reason": "duplicate_file_hash", "rows_loaded": 0}

        now_iso = (effective_time or datetime.now(UTC)).isoformat()
        well_sk_by_uwi: dict[str, int] = {}
        scd2_actions: list[str] = []

        with self._connect() as conn:
            for w in result.well_metadata:
                rec_hash = _compute_well_record_hash(w.well_name, w.operator, w.field, w.location)
                current = conn.execute(
                    """
                    SELECT well_sk, record_hash FROM well_metadata
                    WHERE well_uwi = ? AND is_current = 1
                    """,
                    (w.well_uwi,),
                ).fetchone()

                if current is not None and current["record_hash"] == rec_hash:
                    well_sk_by_uwi[w.well_uwi] = int(current["well_sk"])
                    scd2_actions.append("UNCHANGED")
                else:
                    if current is not None:
                        conn.execute(
                            """
                            UPDATE well_metadata
                            SET effective_to = ?, is_current = 0
                            WHERE well_sk = ?
                            """,
                            (now_iso, int(current["well_sk"])),
                        )
                        scd2_actions.append("SCD2_EXPIRE_AND_INSERT")
                    else:
                        scd2_actions.append("INSERT_NEW")

                    cur = conn.execute(
                        """
                        INSERT INTO well_metadata (
                            well_uwi, well_name, operator, field, location,
                            effective_from, effective_to, is_current, record_hash, source_file_hash
                        ) VALUES (?, ?, ?, ?, ?, ?, NULL, 1, ?, ?)
                        """,
                        (
                            w.well_uwi,
                            w.well_name,
                            w.operator,
                            w.field,
                            w.location,
                            now_iso,
                            rec_hash,
                            w.source_file_hash,
                        ),
                    )
                    if cur.lastrowid is None:
                        raise RuntimeError("Failed to retrieve inserted well_sk")
                    well_sk_by_uwi[w.well_uwi] = int(cur.lastrowid)

            channel_sk_by_id: dict[str, int] = {}
            for ch in result.log_channels:
                w_sk = well_sk_by_uwi[ch.well_uwi]
                cur = conn.execute(
                    """
                    INSERT INTO log_channels (
                        channel_id, well_sk, well_uwi, frame_name, channel_name, canonical_name,
                        long_name, unit, start_depth, stop_depth, depth_unit, data_type,
                        dimension, null_value, sample_count, valid_count, completeness_pct
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ch.channel_id,
                        w_sk,
                        ch.well_uwi,
                        ch.frame_name,
                        ch.channel_name,
                        ch.canonical_name,
                        ch.long_name,
                        ch.unit,
                        ch.start_depth,
                        ch.stop_depth,
                        ch.depth_unit,
                        ch.data_type,
                        ch.dimension,
                        ch.null_value,
                        ch.sample_count,
                        ch.valid_count,
                        ch.completeness_pct,
                    ),
                )
                if cur.lastrowid is None:
                    raise RuntimeError("Failed to retrieve inserted channel_sk")
                channel_sk_by_id[ch.channel_id] = int(cur.lastrowid)

            conn.executemany(
                """
                INSERT INTO log_readings (
                    channel_sk, channel_id, measured_depth, value, is_null_sentinel
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        channel_sk_by_id[r.channel_id],
                        r.channel_id,
                        r.measured_depth,
                        r.value,
                        1 if r.is_null_sentinel else 0,
                    )
                    for r in result.log_readings
                    if r.channel_id in channel_sk_by_id
                ],
            )

            primary_uwi = result.well_metadata[0].well_uwi if result.well_metadata else "UNKNOWN"
            conn.execute(
                """
                INSERT OR REPLACE INTO etl_file_manifest (
                    source_file_hash, source_file_name, well_uwi, status, ingested_at_utc
                ) VALUES (?, ?, ?, 'SUCCEEDED', ?)
                """,
                (result.source_file_hash, result.source_file_name, primary_uwi, now_iso),
            )

        self.record_alerts(alerts)
        self.record_parse_audits(result)
        return {
            "skipped": False,
            "scd2_actions": scd2_actions,
            "channels_loaded": len(result.log_channels),
            "readings_loaded": len(result.log_readings),
            "alerts_logged": len(alerts),
        }

    def query_table(self, table_name: str, limit: int = 50) -> list[dict[str, Any]]:
        allowed = {
            "well_metadata",
            "log_channels",
            "log_readings",
            "quality_alerts",
            "etl_file_manifest",
            "dlis_parse_audit",
        }
        if table_name not in allowed:
            raise ValueError(f"Unsupported table: {table_name}")
        with self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM {table_name} LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
