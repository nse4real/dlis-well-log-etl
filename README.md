# DLIS Well Log ETL Pipeline (Azure Data Factory • Python `dlisio` • Azure SQL SCD Type 2)

[![CI](https://img.shields.io/github/actions/workflow/status/nse4real/dlis-well-log-etl/ci.yml?branch=main&label=CI%20Pipeline)](https://github.com/nse4real/dlis-well-log-etl/actions)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Azure Data Factory](https://img.shields.io/badge/Azure-Data%20Factory-0078D4?logo=microsoftazure&logoColor=white)](infra/arm/adf/adf_arm_template.json)
[![Azure SQL](https://img.shields.io/badge/Azure-SQL%20SCD%20Type%202-0078D4?logo=microsoftsqlserver&logoColor=white)](sql/02_stored_procedures.sql)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **New to Data Engineering or Azure?** Start with the **[Plain-English Overview (Non-Technical Guide)](docs/plain-english/README.md)** — every technical document in this repository has a plain-language companion.

> **Engineering Summary:** Automated petroleum data engineering pipeline that extracts binary **API RP66 v1 (DLIS)** wireline well logs from North Sea / UKCS open releases, decodes frames & channels in Python (`dlisio`), enforces **YAML Data Contracts** and **Schema Drift Detection**, stages Snappy **Parquet** in **ADLS Gen2**, and loads **Azure SQL Database** with **Slowly Changing Dimension Type 2** operator tracking and dead-letter **Quarantine Replay**.

---

## At a Glance

| Question | Answer |
|---|---|
| **What real problem does it solve?** | Offshore oil and gas well logs arrive in binary `.DLIS` files that SQL databases and standard ETL tools cannot read directly, often with mixed depth units (`0.1 in` vs. `meters`), broken vendor endings, and ownership changes over time. |
| **How does the cloud pipeline help?** | It automatically deduplicates incoming files (`SHA-256`), converts depths to standardized meters, blocks bad vendor deliveries into a `quarantine/` folder with email alerts, and preserves historical well operators in Azure SQL. |
| **What is the live proof?** | Executed end-to-end in Microsoft Azure (`ukwest`) on real North Sea well **`UKCS 206/05a-3`** (`11/11` Azure Data Factory activities succeeded): **47 channels**, **102,627 rows**, **0 contract breaches**, plus `HTTP 422` quarantine isolation tested on malformed files. |

<p align="center">
  <img src="docs/pipeline_story.gif" alt="DLIS binary well log decoding flow into Parquet and Azure SQL" width="640" />
</p>

## Documentation Guide (Technical & Plain-English)

Every Markdown document in this repository is paired with a jargon-free **Plain-English** version:

| Document | Technical Version | Plain-English Version |
|---|---|---|
| **Project Overview** | [README.md](README.md) *(this page)* | [Plain-English Overview](docs/plain-english/README.md) |
| **Why Each Architecture Choice Was Made** | [Design Decisions (ADRs)](docs/design_decisions.md) | [Plain-English Design Decisions](docs/plain-english/design_decisions.md) |
| **Cloud Deployment & Verification Guide** | [Azure Deployment Guide](docs/azure_deployment_guide.md) | [Plain-English Cloud Setup Guide](docs/plain-english/azure_deployment_guide.md) |

---

## Architecture

![DLIS Well Log ETL Pipeline Architecture](docs/architecture.svg?v=2)

Editable Excalidraw source: [`docs/architecture.excalidraw`](docs/architecture.excalidraw) | High-res PNG: [`docs/architecture.png`](docs/architecture.png?v=2)

### End-to-End Flow
1. **Incremental Manifest Check (`Lookup_Ingested_File_Manifest`)**: Azure Data Factory queries `dbo.etl_file_manifest` (keyed on SHA-256 file hash) and pre-warms the Python Azure Function (`/api/health_warmup`) to eliminate cold-start timeouts.
2. **Ingestion (`Copy_NSTA_HTTP_To_ADLS_Raw`)**: Net-new or modified binary `.DLIS` files are streamed into the immutable ADLS Gen2 `raw/` container.
3. **Binary Parse & Contract Gate (`Invoke_Dlis_Parser_And_Contract_Validator`)**: Python 3.11 Azure Function decodes RP66 logical files & frames with `dlisio`, normalizes depth units (`0.1 in`, `ft` → `m`) and null sentinels (`-999.25`), maps PWLS channel aliases, checks `contracts/well_log_contract.yaml` + schema baselines, and writes 5 Snappy Parquet tables to `staging/`.
4. **Quarantine & Alerting**: Truncated/malformed DLIS files or `CRITICAL` contract/schema-drift breaches route to `quarantine/` with a `*.error.json` sidecar, emit structured JSON logs to **Azure Monitor**, log breaches to `dbo.quality_alerts`, and trigger an **Azure Logic App** failure email.
5. **Warehouse Load & SCD Type 2**: ADF Copy Activities load staged Parquet into `stg.*`, then `dbo.usp_merge_well_metadata_scd2` tracks operator/field changes over time before `dbo.usp_load_channels_and_readings` populates `dbo.log_channels` and `dbo.log_readings`.

---

## Verified Output on Real North Sea Well Data (`UKCS 206/05a-3`)

Running the pipeline against the real released UKCS West of Shetland wireline file [`206_05a-_3_DWL_DWL_WIRE_258276498.DLIS`](scripts/fetch_sample_dlis.py) (540,372 bytes, SHA-256 `5f05f8da...`):

### `well_metadata` (SCD Type 2)
| `well_sk` | `well_uwi` | `well_name` | `operator` | `field` | `location` | `is_current` |
|---:|---|---|---|---|---|---:|
| 1 | `206/05a-3` | `206/05a-3` | `Faroe Petroleum` | `Fulla` | `Fulla (Producer: Schlumberger)` | `1` |

### `log_channels` (47 Channels across Frames `2000T` & `800T`, Depth Normalized `0.1 in` → `m`)
| `frame_name` | `channel_name` | `canonical_name` | `long_name` | `unit` | `start_depth (m)` | `stop_depth (m)` | `sample_count` | `completeness_pct` |
|---|---|---|---|---|---:|---:|---:|---:|
| `2000T` | `TIME` | `TIME` | 1 second River Time | `ms` | 2165.62 | 2268.99 | 921 | 100.0% |
| `2000T` | `TDEP` | `DEPT` | 1 second River Depth | `0.1 in` | 2165.62 | 2268.99 | 921 | 100.0% |
| `2000T` | `TENS_SL` | `TENS_SL` | Cable Tension | `lbf` | 2165.62 | 2268.99 | 921 | 100.0% |
| `800T` | `TDEP` | `DEPT` | MSCT depth channel | `0.1 in` | 2165.62 | 2268.99 | 2,301 | 100.0% |
| `800T` | `CMDV` | `CMDV` | Coring Motor Downhole Voltage | `V` | 2165.62 | 2268.99 | 2,301 | 100.0% |
| `800T` | `CMPR` | `CMPR` | Coring Motor Pressure | `psi` | 2165.62 | 2268.99 | 2,301 | 100.0% |

- **Total rows extracted into `log_readings`:** `102,627` depth-indexed measurements
- **Parquet staging files written:** `well_metadata.parquet`, `log_channels.parquet`, `log_readings.parquet`, `quality_alerts.parquet`, `parse_audit.parquet`
- **Malformed DLIS test (`malformed_last_logical_file.dlis`):** Safely caught `RuntimeError` (`File truncated in Logical Record Segment`), quarantined file + `*.error.json` sidecar, returned HTTP `422`.

---

## Live Azure Deployment Proof (Step-by-Step)

Deployed live to Microsoft Azure (`rg-dlis-well-log-etl`, Region: `ukwest`) and executed ADF pipeline run `7d448d10-f765-11f1-9c37-9009dfb96170` end-to-end against real UKCS well `206/05a-3`:

1. **Provisioned Resource Group (`rg-dlis-well-log-etl`)**
   ![Step 1/8 — Azure Resource Group](docs/screenshots/01_azure_resource_group.png?v=2)
2. **ADLS Gen2 Medallion Zones (`raw/`, `staging/`, `quarantine/`)**
   ![Step 2/8 — ADLS Gen2 Containers](docs/screenshots/02_adls_gen2_containers.png?v=2)
3. **Python 3.11 Azure Function Endpoints (`/api/health_warmup` & `/api/parse_dlis`)**
   ![Step 3/8 — Azure Function Endpoints](docs/screenshots/03_azure_function_endpoints.png?v=2)
4. **Azure Data Factory Pipeline Authoring (`pl_dlis_well_log_etl`)**
   ![Step 4/8 — ADF Pipeline Authoring](docs/screenshots/04_adf_pipeline_authoring.png?v=2)
5. **ADF Monitor: 11/11 Activities Succeeded (`7d448d10-f765-11f1-9c37-9009dfb96170`)**
   ![Step 5/8 — ADF Pipeline Run Succeeded](docs/screenshots/05_adf_pipeline_run_succeeded.png?v=2)
6. **Live Azure SQL `dbo.well_metadata` (`206/05a-3`, `Faroe Petroleum`, `Fulla`)**
   ![Step 6/8 — Azure SQL Well Metadata](docs/screenshots/06_azure_sql_well_metadata.png?v=2)
7. **Live Azure SQL `dbo.log_channels` (47 Channels) & `dbo.log_readings` (102,627 Rows)**
   ![Step 7/8 — Azure SQL Channels & Readings](docs/screenshots/07_azure_sql_channels_and_readings.png?v=2)
8. **ADLS Gen2 Dead-Letter Quarantine (`malformed_test.dlis` + `malformed_test.error.json`)**
   ![Step 8/8 — ADLS Quarantine Sidecar](docs/screenshots/08_azure_monitor_and_quarantine.png?v=2)

---

## Key Design Decisions

Full Architecture Decision Records: [`docs/design_decisions.md`](docs/design_decisions.md) | Non-technical summary: [`Plain-English Design Decisions`](docs/plain-english/design_decisions.md)

- **Why ADLS Gen2 Staging Zones (`raw/`, `staging/`, `quarantine/`)?** Preserves immutable binary RP66 files for audit/replay, isolates typed Snappy Parquet for bulk SQL loading, and quarantines vendor-corrupted files with structured JSON diagnostics from day one.
- **Why Azure Function (`dlisio`) over ADF Mapping Data Flows?** ADF Mapping Data Flows have no native binary DLIS parser. Delegating RP66 decoding to Python 3.11 + `dlisio` inside an HTTP Azure Function (with a `/health_warmup` pre-warm activity before pipeline loops) solves binary parsing cleanly without Spark cluster startup overhead.
- **Why Parquet Staging before Azure SQL Copy?** Avoids large JSON HTTP payloads and decouples schema enforcement (`pyarrow.Schema` + drift detection) from high-throughput SQL `Copy` activity into `stg.*` tables.
- **Why SCD Type 2 on `well_metadata`?** UKCS well operatorship changes through asset acquisitions; tracking `effective_from`, `effective_to`, and `is_current` preserves point-in-time historical attribution.
- **Why No BI Dashboard?** Intentionally scoped to backend data engineering rigor (orchestration, binary parsing, contracts, idempotency, SCD2) rather than visualization fluff.

---

## Known Gaps & Production Hardening

If promoting this pipeline from portfolio/dev to an enterprise UKCS production workload:
1. **Secrets Management:** Replace template parameter connection strings/SQL passwords with **Azure Key Vault** references + **System-Assigned Managed Identities** across ADF and Azure Functions.
2. **Network Isolation:** Place ADLS Gen2, Azure SQL, and the Function App inside a **VNet with Private Endpoints** and disable public Azure SQL firewall rules.
3. **Compute Scaling:** Move the Function App from Consumption (`Y1`) to **Flex Consumption or Elastic Premium (`EP1`)** with VNet integration to prevent cold starts and support multi-hundred-MB acoustic/image DLIS logs.
4. **SQL Partitioning & Indexing:** Partition `dbo.log_readings` by `well_sk` or depth bands with clustered columnstore compression once readings exceed tens of millions of rows.
5. **NSTA NDR API Credentials:** Wire authenticated token retrieval for automated polling of newly released UK National Data Repository packages.

---

## Repository Structure

```text
dlis-well-log-etl/
├── .github/workflows/ci.yml        # Ruff, Mypy, Pytest (92% cov), ARM validation
├── azure_function/                 # Python 3.11 Azure Function (/parse_dlis, /health_warmup)
├── contracts/
│   ├── source_manifest.json        # UKCS / North Sea DLIS manifest
│   └── well_log_contract.yaml      # PWLS aliases, units, depth bounds, schema drift rules
├── docs/
│   ├── plain-english/                # Non-technical companions for every Markdown doc in the repo
│   │   ├── README.md                 # Jargon-free overview for hiring managers & energy leaders
│   │   ├── azure_deployment_guide.md # Plain-English cloud deployment & proof checklist
│   │   └── design_decisions.md       # Plain-English breakdown of each engineering decision
│   ├── architecture.excalidraw       # Editable Excalidraw diagram
│   ├── architecture.svg / .png       # Vector & headless-Chrome rendered architecture visuals
│   ├── azure_deployment_guide.md     # Live Azure deploy & screenshot verification guide
│   ├── design_decisions.md           # Architecture Decision Records (ADRs)
│   ├── pipeline_story.gif            # Animated stick-scene pipeline vignette
│   └── screenshots/                  # 8 step-by-step labelled live Azure proof PNGs
├── infra/
│   ├── arm/                        # Master ARM template + ADF linked services/datasets/pipelines
│   └── scripts/deploy_azure.ps1    # Automated Azure CLI deployment script
├── scripts/
│   ├── blur_screenshots.py         # Automated PII redaction for Azure Portal PNGs
│   ├── fetch_sample_dlis.py        # Reproducible UKCS DLIS sample downloader
│   ├── render_architecture.py      # Headless Chrome HTML/SVG architecture renderer
│   └── render_stick_gif.py         # Stick-scene animated GIF renderer
├── sql/
│   ├── 01_schema.sql               # Azure SQL DDL (SCD2, channels, readings, alerts, manifest)
│   ├── 02_stored_procedures.sql    # Atomic SCD2 merge & staging load procedures
│   └── 03_analytical_queries.sql   # Formation depth slice & completeness SQL queries
├── src/dlis_etl/                   # Core Python ETL package
└── tests/                          # 18 offline unit & integration tests
```

---

## Local Quickstart

```powershell
# 1. Create Python 3.11 venv and install dependencies
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[azure,dev]"

# 2. Fetch real UKCS North Sea DLIS sample (206/05a-3)
.venv\Scripts\python.exe scripts\fetch_sample_dlis.py

# 3. Run ETL end-to-end locally (parses DLIS, validates contract, writes Parquet & SQLite SCD2)
.venv\Scripts\python.exe -m dlis_etl run data\sample\206_05a-_3_DWL_DWL_WIRE_258276498.DLIS

# 4. Inspect loaded tables
.venv\Scripts\python.exe -m dlis_etl inspect-db --table well_metadata
.venv\Scripts\python.exe -m dlis_etl inspect-db --table log_channels --limit 10

# 5. Run full CI checks locally
ruff check src tests azure_function scripts
mypy src
pytest -v --cov=src/dlis_etl
```

---

**Author:** [Senam Udoh](https://github.com/nse4real) — Senior Data Engineer (London, UK)
