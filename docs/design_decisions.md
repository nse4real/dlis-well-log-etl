> **Plain-English version:** Prefer a non-technical explanation of why these choices matter? Read **[Plain-English Design Decisions](plain-english/design_decisions.md)** or visit the **[Plain-English Overview](plain-english/README.md)** · **[Back to Technical README](../README.md)**

# Architecture Decision Records (ADRs)

## ADR-001: ADLS Gen2 Staging Zones (`raw/`, `staging/`, `quarantine/`)
- **Context:** Binary RP66 v1 DLIS files cannot be queried directly by SQL engines or Spark without custom binary decoding, and malformed vendor files should never pollute curated tables.
- **Decision:** Separate Azure Data Lake Storage Gen2 (with Hierarchical Namespace enabled) into three immutable/purpose-built containers:
  - `raw/`: Untouched binary `.DLIS` files fetched from NSTA/UKCS portals for full auditability and replay.
  - `staging/`: Strictly typed, Snappy-compressed Parquet files (`well_metadata`, `log_channels`, `log_readings`, `quality_alerts`, `parse_audit`) validated against `contracts/well_log_contract.yaml`.
  - `quarantine/`: Dead-letter container storing malformed `.DLIS` binaries alongside a deterministic `*.error.json` sidecar containing frame index, exception type, and replay metadata.
- **Trade-off:** Adds minimal storage cost for raw + staging copies while guaranteeing idempotent reprocessing and zero corrupt loads into Azure SQL.

## ADR-002: ADF Azure Function Activity (`dlisio`) over Mapping Data Flows
- **Context:** Azure Data Factory Mapping Data Flows natively support CSV, JSON, Parquet, Avro, and ORC, but have no native connector for the petroleum industry's binary API RP66 v1 (DLIS) format.
- **Decision:** Use an ADF `AzureFunctionActivity` running Python 3.11 + Equinor's `dlisio` C++/Python library to parse logical files, frames, and channels into schema-enforced Parquet files in `staging/`.
- **Mitigation for Cold-Start Latency:** The ADF pipeline invokes `GET /api/health_warmup` prior to parsing loops, and production deployments target Azure Functions Premium (EP1) or Flex Consumption plans with `functionTimeout: 00:10:00`.

## ADR-003: Parquet Staging Before Azure SQL Copy Activity
- **Context:** Pushing hundreds of thousands of row-level readings synchronously over HTTP JSON from an Azure Function to Azure SQL causes payload bloat, memory pressure, and fragile retries.
- **Decision:** Write columnar Snappy Parquet files with explicit `pyarrow.Schema` definitions into ADLS `staging/`, then let ADF's native high-throughput `Copy` activity bulk-insert into Azure SQL `stg.*` tables.
- **Benefit:** Decouples binary parsing from SQL bulk loading, enforces schema drift checks prior to SQL insertion, and mirrors Microsoft Fabric / DP-700 lakehouse-to-warehouse patterns.

## ADR-004: Slowly Changing Dimension Type 2 on `dbo.well_metadata`
- **Context:** North Sea / UKCS licenses and well operatorship frequently change hands across M&A cycles (e.g., Faroe Petroleum -> DNO -> Ithaca Energy). Overwriting `operator` destroys historical attribution for legacy production & petrophysical audits.
- **Decision:** Track `well_metadata` with `well_sk` surrogate keys, `effective_from`, `effective_to`, `is_current`, and a SHA-256 `record_hash` across tracked attributes (`well_name|operator|field|location`). When a change is detected, `dbo.usp_merge_well_metadata_scd2` atomically expires the prior active row and inserts a new current version.

## ADR-005: Depth Unit Normalization (`0.1 in` / `ft` → `meters`) & Data Contract YAML
- **Context:** Real Schlumberger DLIS files (such as UKCS well `206/05a-3`) store `TDEP` in `0.1 in` (`852,606` to `893,304`), whereas contracts and cross-well analytics standardize on meters (`2,165.62 m` to `2,268.99 m`).
- **Decision:** Normalize depth units during extraction into `measured_depth` (meters) while preserving the native `unit` metadata in `log_channels`, then validate PWLS channel aliases, units, completeness, bounds, and DataFrame column counts against `contracts/well_log_contract.yaml`. Critical breaches halt the pipeline, log to `dbo.quality_alerts`, quarantine the file, and trigger Logic App alerts.
