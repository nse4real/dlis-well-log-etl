> **Reading Level:** Plain-English Cloud Setup & Verification Guide
>
> Switch anytime: [Technical Deployment Guide](../azure_deployment_guide.md) · [Plain-English Project Overview](README.md) · [Technical README](../../README.md)

# Plain-English Azure Cloud Setup & Proof Guide

Instead of clicking dozens of buttons manually in the Azure portal, this repository ships automated **Infrastructure as Code** templates so the entire pipeline can be recreated consistently with one script (`infra/scripts/deploy_azure.ps1`).

## 1. What You Need First

- A Microsoft Azure account (a free-tier account works for development testing)
- Standard Azure command tools (`az`, `func`, and a SQL query client or the Azure Portal browser editor)

## 2. What One Deployment Command Sets Up Automatically

Running the automated deployment script reads `infra/arm/azuredeploy.json` and `infra/arm/adf/adf_arm_template.json` to create and wire together six cloud building blocks inside one Resource Group (`rg-dlis-well-log-etl`):

1. **Cloud File Storage (`ADLS Gen2`)** — Creates the three folders (`raw`, `staging`, and `quarantine`) so original files, cleaned data, and rejected files stay separated.
2. **Reporting Database (`Azure SQL`)** — Creates the `dlis_well_logs` database along with all tables and historical update procedures.
3. **Python Translation Service (`Azure Function`)** — Publishes the `dlisio` binary parser (`/api/parse_dlis`) and warm-up route (`/api/health_warmup`).
4. **Operational Monitoring (`Log Analytics & Application Insights`)** — Captures structured execution records whenever a file is processed or rejected.
5. **Failure Notification Workflow (`Azure Logic App`)** — Sends an email alert whenever a malformed file or pipeline error occurs.
6. **Workflow Orchestrator (`Azure Data Factory`)** — Publishes both the main ETL assembly line (`pl_dlis_well_log_etl`) and the dead-letter replay workflow (`pl_dlis_quarantine_replay`).

## 3. How Live Execution Is Verified (The 8 Proof Checkpoints)

Every screenshot saved in `docs/screenshots/` corresponds to a real verification check on the live Azure environment:

1. **Resource Group Overview (`01`)** — Confirms all 11 cloud resources exist together in one group.
2. **Storage Containers (`02`)** — Confirms the `raw/`, `staging/`, and `quarantine/` folders contain real uploaded and parsed outputs.
3. **Python Translator Endpoints (`03`)** — Confirms both `health_warmup` and `parse_dlis_http` endpoints are enabled and running.
4. **Pipeline Assembly View (`04`)** — Shows the exact visual sequence of steps inside Azure Data Factory Studio.
5. **Live Green Pipeline Run (`05`)** — Proves run `7d448d10` completed all 11 steps cleanly on real North Sea well `206/05a-3`.
6. **SQL Well Metadata Query (`06`)** — Shows well `206/05a-3` (`Faroe Petroleum`, `Fulla` field) with date-stamped history columns active.
7. **SQL Channels & Measurements Query (`07`)** — Shows all `47` sensor channels and `102,627` depth-indexed readings stored and queryable.
8. **Quarantine Fault Test (`08`)** — Shows a deliberately broken file (`malformed_test`) safely isolated in `quarantine/` alongside its `.error.json` explanation file.
