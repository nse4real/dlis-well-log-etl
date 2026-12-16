> **Plain-English version:** Want a non-technical summary of what this deployment script builds and what the 8 screenshots prove? Read the **[Plain-English Cloud Setup Guide](plain-english/azure_deployment_guide.md)** or visit the **[Plain-English Overview](plain-english/README.md)** · **[Back to Technical README](../README.md)**

# Azure Deployment & Step-by-Step Verification Guide

This guide documents how to deploy the full **DLIS Well Log ETL Pipeline** to Microsoft Azure and capture step-by-step screenshots proving live end-to-end execution.

## 1. Prerequisites
- Azure subscription (Azure Free Account or standard subscription)
- Azure CLI (`az`), Azure Functions Core Tools (`func`), and `sqlcmd` (or Azure Portal Query Editor)

## 2. One-Command Deployment
```powershell
az login
.\infra\scripts\deploy_azure.ps1 `
    -ResourceGroup "rg-dlis-well-log-etl" `
    -Location "uksouth" `
    -SqlAdminPassword "<StrongPassword123!>" `
    -AlertEmail "<your-email@example.com>"
```

What `deploy_azure.ps1` provisions via [`infra/arm/azuredeploy.json`](../infra/arm/azuredeploy.json) and [`infra/arm/adf/adf_arm_template.json`](../infra/arm/adf/adf_arm_template.json):
1. **ADLS Gen2 Storage Account** (`isHnsEnabled: true`) with `raw`, `staging`, and `quarantine` containers
2. **Azure SQL Server + Database** (`dlis_well_logs`) with `01_schema.sql` and `02_stored_procedures.sql`
3. **Azure Function App (Python 3.11)** hosting `/api/health_warmup` and `/api/parse_dlis`
4. **Log Analytics Workspace + Application Insights** for structured JSON telemetry
5. **Azure Logic App** HTTP alert workflow for pipeline failure notifications
6. **Azure Data Factory** with `pl_dlis_well_log_etl` and `pl_dlis_quarantine_replay`

## 3. Recommended Portfolio Screenshot Checklist
Capture and save clearly labelled screenshots in `docs/screenshots/` as proof of live Azure execution:

1. `01_azure_resource_group.png` — Resource Group overview showing ADLS Gen2, ADF, Azure SQL, Function App, Logic App, and Log Analytics.
2. `02_adls_gen2_containers.png` — Storage Browser showing `raw/`, `staging/`, and `quarantine/` containers with the landed `.DLIS` and `.parquet` artifacts.
3. `03_azure_function_endpoints.png` — Azure Function App overview & `parse_dlis` / `health_warmup` endpoints.
4. `04_adf_pipeline_authoring.png` — ADF Studio canvas for `pl_dlis_well_log_etl` showing activity chaining (`PreWarm` → `Lookup` → `If_Net_New` → `Copy` → `AzureFunction` → `SQL SCD2`).
5. `05_adf_pipeline_run_succeeded.png` — ADF Monitor showing a green `Succeeded` pipeline run with activity durations.
6. `06_azure_sql_well_metadata.png` — Azure SQL Query Editor showing `SELECT * FROM dbo.well_metadata` populated with real North Sea well `206/05a-3` and SCD Type 2 history (`is_current`, `effective_from`, `effective_to`).
7. `07_azure_sql_channels_and_readings.png` — Azure SQL query showing `dbo.log_channels` (47 channels) and `dbo.log_readings` (102,627 readings).
8. `08_azure_monitor_and_quarantine.png` — Log Analytics / `quarantine/` JSON sidecar showing malformed-DLIS error isolation (`file_name`, `frame_index`, `error_type`).
