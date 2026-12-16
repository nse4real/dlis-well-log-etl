> **Reading Level:** Plain-English Guide (for Hiring Managers, Energy Leaders, and Non-Technical Readers)
>
> Switch anytime: [Technical README](../../README.md) · [Plain-English Design Decisions](design_decisions.md) · [Plain-English Cloud Setup Guide](azure_deployment_guide.md)

# North Sea Well Log Cloud Pipeline — Plain-English Guide

## What This Project Does in One Minute

When oil and gas companies drill a well offshore in the North Sea, specialized instruments are lowered down the wellbore to measure rock density, electrical resistivity, natural radiation, and fluid pressure at every fraction of an inch. Those measurements are saved in a dense binary file format called **DLIS** (`API RP66 v1`).

Unlike a spreadsheet or CSV, a DLIS file cannot be opened in Excel, read directly by SQL databases, or loaded by standard cloud copy tools. Worse, vendor files frequently arrive with mismatched depth units (such as **tenths of an inch** mixed alongside **meters**), placeholder error numbers (`-999.25`), inconsistent sensor labels, or corrupted endings—and oil fields regularly change operators through mergers and acquisitions.

**This project builds an automated Microsoft Azure cloud factory that:**
1. Downloads real binary North Sea well files safely and skips files already processed.
2. Translates binary sensor recordings into clean, standardized measurements in meters.
3. Stops bad, incomplete, or mismatched vendor files before they touch the reporting database and mails an automatic alert.
4. Saves an unchangeable history of which company operated each well over time so past audits never break.

<p align="center">
  <img src="../pipeline_story.gif" alt="Animated overview showing a raw binary DLIS file converted into Parquet and loaded into Azure SQL" width="640" />
</p>

---

## Real-World Problems It Solves

| Real Business Risk | What Goes Wrong Without Controls | How This Pipeline Protects the Data |
|---|---|---|
| **Opaque Binary Files** | Engineers spend hours manually writing one-off desktop scripts to unpack sensor tapes. | A dedicated cloud translator reads the binary DLIS structure automatically on every run. |
| **Silent Unit Mix-Ups** | Depths recorded in `0.1 in` (`852,606`) get treated as `meters`, putting rock formations 850 km underground. | Every depth curve is converted automatically to standardized meters (`2,165.62 m – 2,268.99 m`). |
| **Corrupted Vendor Deliveries** | One truncated file crashes the entire overnight batch or leaves partial rows in SQL. | Bad files are diverted to a **Quarantine** folder with an explanation file and trigger an email alert. |
| **Corporate Takeovers** | When an asset sells (for example, `Faroe Petroleum` transferring ownership), overwriting the company name erases history. | An ownership ledger keeps old rows stamped with start/end dates alongside the active operator. |
| **Duplicate Loads** | Re-running yesterday's job doubles every depth measurement in reports. | Every file gets a digital fingerprint (`SHA-256`) checked before any download starts. |

---

## How the Pipeline Works (Everyday Step-by-Step)

![DLIS Well Log ETL Pipeline Architecture](../architecture.svg?v=2)

1. **The Front Check-In Desk (Duplicate Check):**
   Before downloading anything, Microsoft Azure checks a digital logbook using each file's unique fingerprint. If the file has already been processed safely, it skips the work cleanly.
2. **Three Separate Storage Rooms (`raw/`, `staging/`, `quarantine/`):**
   - **Raw Room (`raw/`):** Keeps the exact untouched binary file as received from the UK North Sea portal for regulatory audit.
   - **Staging Room (`staging/`):** Stores clean, checked, high-speed tables ready for the database.
   - **Quarantine Room (`quarantine/`):** Holds any damaged or rule-breaking file along with a plain-text report explaining which rule failed so engineers can inspect and replay it later.
3. **The Specialist Translator & Inspector:**
   A lightweight Python cloud service (`dlisio`) opens the binary log, converts depths to meters, filters out sensor missing-value codes (`-999.25`), standardizes channel names, and checks every column against a written quality rulebook (`contracts/well_log_contract.yaml`).
4. **The Ownership & Measurement Warehouse (Azure SQL):**
   Validated sensor data lands in structured database tables, while well ownership records preserve past operators with `effective_from`, `effective_to`, and `is_current` flags (`Slowly Changing Dimension Type 2`).
5. **Automated Alarms & Health Logs:**
   Every step writes searchable operational logs, and failed runs notify the support team immediately.

---

## Verified Real-Data Proof (North Sea Well `206/05a-3`)

This is not synthetic toy data. The live Microsoft Azure pipeline was deployed and tested end-to-end against real public UK Continental Shelf wireline data from the **Fulla** field (`UKCS 206/05a-3`, operated by **Faroe Petroleum**):

- **Input File Processed:** `206_05a-_3_DWL_DWL_WIRE_258276498.DLIS` (`540,372 bytes`)
- **Cloud Workflow Steps Completed:** `11 / 11` green in live Azure Data Factory run `7d448d10-f765-11f1-9c37-9009dfb96170`
- **Cleaned Measurements Loaded into SQL:** `47` sensor channels and `102,627` depth-indexed readings (`2,165.62 m` to `2,268.99 m`)
- **Quality & Schema Violations:** `0` critical contract breaches and `0` unexpected column changes
- **Fault-Tolerance Proof:** Feeding a deliberately broken file (`malformed_last_logical_file.dlis`) cleanly stopped bad data with status `HTTP 422` and wrote both the file and its `.error.json` diagnostic report into `quarantine/`
- **Automated Test Suite:** `18` local automated tests pass before every change merges

---

## Live Cloud Proof (What Each Screenshot Shows)

Every image below was captured directly from the live Azure deployment in `ukwest` (with account email, tenant directory, and subscription identifiers blurred for security):

1. **All 11 Cloud Services Running Together** — Storage, Data Factory, Python translator, SQL database, monitoring logs, and alerting deployed under one Resource Group.
   ![Step 1/8 — Azure Resource Group](../screenshots/01_azure_resource_group.png?v=2)
2. **Three-Zone Data Lake Containers** — Showing the clean separation between `raw/`, `staging/`, and `quarantine/`.
   ![Step 2/8 — ADLS Gen2 Containers](../screenshots/02_adls_gen2_containers.png?v=2)
3. **Serverless Translator App** — The running Python cloud service with warm-up and binary translation endpoints.
   ![Step 3/8 — Azure Function Endpoints](../screenshots/03_azure_function_endpoints.png?v=2)
4. **Visual Workflow Canvas** — The step-by-step cloud assembly line connecting fingerprint lookup, download, translation, quality checks, and SQL loading.
   ![Step 4/8 — ADF Pipeline Authoring](../screenshots/04_adf_pipeline_authoring.png?v=2)
5. **11/11 Completed Steps on Real Well Data** — Live green execution log proving `UKCS 206/05a-3` ran cleanly start to finish.
   ![Step 5/8 — ADF Pipeline Run Succeeded](../screenshots/05_adf_pipeline_run_succeeded.png?v=2)
6. **Live Well Ownership Table** — Querying Azure SQL confirms `206/05a-3`, `Faroe Petroleum`, and `Fulla` with date-stamped history tracking.
   ![Step 6/8 — Azure SQL Well Metadata](../screenshots/06_azure_sql_well_metadata.png?v=2)
7. **Live Sensor Channels & 102,627 Readings** — Querying the curated SQL tables confirms all `47` sensor channels and `102,627` measurements are ready for analysis.
   ![Step 7/8 — Azure SQL Channels & Readings](../screenshots/07_azure_sql_channels_and_readings.png?v=2)
8. **Broken-File Quarantine Proof** — Proving damaged vendor files are isolated safely inside `quarantine/` with an error explanation file rather than corrupting the database.
   ![Step 8/8 — ADLS Quarantine Sidecar](../screenshots/08_azure_monitor_and_quarantine.png?v=2)

---

## Read More

- [Why We Built It This Way (Plain-English Design Decisions)](design_decisions.md) · [Technical ADRs](../design_decisions.md)
- [Cloud Setup & Verification Checklist (Plain-English)](azure_deployment_guide.md) · [Technical Deployment Guide](../azure_deployment_guide.md)
- [Full Technical Repository Home](../../README.md)

**Author:** [Senam Udoh](https://github.com/nse4real) — Senior Data Engineer (London, UK)
