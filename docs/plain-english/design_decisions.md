> **Reading Level:** Plain-English Guide (Why Each Architectural Choice Was Made)
>
> Switch anytime: [Technical ADRs](../design_decisions.md) · [Plain-English Project Overview](README.md) · [Technical README](../../README.md)

# Plain-English Architecture Decisions

Every major engineering choice in this project exists to prevent a specific real-world failure mode in oil and gas data operations. Here is the plain-English reasoning behind the 5 core decisions.

---

## 1. Three Separate Cloud Folders (`raw`, `staging`, `quarantine`)

- **The Problem:** Mixing original files, cleaned tables, and broken vendor deliveries in the same bucket makes audits impossible and risks corrupting downstream analytics whenever a corrupted file arrives.
- **What We Built:** Three strictly separated storage rooms inside Azure Data Lake Storage Gen2:
  - `raw/` stores untouched original `.DLIS` files as permanent source evidence.
  - `staging/` holds clean, standardized Snappy Parquet files ready for fast database loading.
  - `quarantine/` catches damaged or rule-breaking files alongside an `.error.json` explanation note.
- **Why It Matters:** For a tiny extra storage cost, teams can re-run historical files safely anytime without risking dirty numbers in live SQL reports.

## 2. Using a Focused Python Cloud Function Instead of Built-In Visual Tools

- **The Problem:** Azure Data Factory's built-in visual transform engine understands CSV, JSON, and Parquet, but cannot open binary `API RP66 v1` well logs. Spinning up a heavy Spark cluster just to read a 540 KB file would waste compute budget and slow down startup.
- **What We Built:** A dedicated serverless Python 3.11 Azure Function running Equinor's specialized `dlisio` library, plus a lightweight warm-up step (`/api/health_warmup`) triggered at the start of every pipeline run.
- **Why It Matters:** We keep serverless pay-per-use efficiency while getting exact, domain-accurate binary parsing without cold-start timeouts.

## 3. Saving Clean Parquet Files Before Loading Azure SQL

- **The Problem:** Sending 100,000+ depth rows directly over web JSON from a function into a SQL database creates oversized network payloads, timeouts, and messy partial-load retries.
- **What We Built:** The Python translator saves strictly typed, column-checked **Parquet** files to `staging/` first, then Azure Data Factory performs a high-speed bulk copy into SQL staging tables.
- **Why It Matters:** Decoding and database insertion stay decoupled. If SQL goes offline temporarily, the clean Parquet files are already validated and safe on disk.

## 4. Tracking Asset Ownership History Instead of Overwriting It (SCD Type 2)

- **The Problem:** North Sea oil licenses and well operatorship regularly change hands through corporate acquisitions (for example, `Faroe Petroleum` → `DNO` → `Ithaca Energy`). Overwriting the operator column wipes out who operated a well at an earlier point in time.
- **What We Built:** A Slowly Changing Dimension Type 2 (`SCD Type 2`) pattern in `dbo.well_metadata` where each change closes the previous active row with an `effective_to` timestamp and inserts a new row marked `is_current = 1`.
- **Why It Matters:** Compliance, reservoir audits, and historical reporting can query well ownership accurately as of *any* historical date.

## 5. Converting Depth Units to Meters & Enforcing Quality Contracts

- **The Problem:** Real wireline logs often record measured depth (`TDEP`) in unusual units like **tenths of an inch** (`0.1 in`, e.g., values from `852,606` to `893,304`) while geologists and contracts expect **meters** (`2,165.62 m` to `2,268.99 m`). Silent schema shifts or placeholder values (`-999.25`) easily slip past naive pipelines.
- **What We Built:** Automatic unit conversion during extraction (while keeping the original unit label recorded for reference) followed by strict validation against `contracts/well_log_contract.yaml`. Any critical failure halts the load, records the reason in `dbo.quality_alerts`, quarantines the file, and sends an email alert.
- **Why It Matters:** Bad data never silently enters production tables—errors surface immediately with actionable context.
