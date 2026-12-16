<#
.SYNOPSIS
    Deploys the DLIS Well Log ETL infrastructure (ADLS Gen2, Azure SQL, Function App,
    Logic App, Azure Monitor, and Azure Data Factory) and publishes the ADF pipelines.
.EXAMPLE
    .\infra\scripts\deploy_azure.ps1 -ResourceGroup "rg-dlis-well-log-etl" -Location "uksouth" -SqlAdminPassword "<StrongPassword>"
#>
param(
    [string]$ResourceGroup = "rg-dlis-well-log-etl",
    [string]$Location = "ukwest",
    [string]$ProjectPrefix = "dlisetl",
    [string]$SqlAdminLogin = "dlisadmin",
    [Parameter(Mandatory = $true)]
    [string]$SqlAdminPassword,
    [string]$AlertEmail = "alerts@example.com"
)

$ErrorActionPreference = "Stop"
$env:PATH = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin;C:\Program Files\Microsoft\Azure Functions Core Tools;" + $env:PATH

Write-Host "[1/6] Creating Resource Group '$ResourceGroup' in '$Location'..."
az group create --name $ResourceGroup --location $Location | Out-Null

Write-Host "[2/6] Deploying core Azure infrastructure via ARM template..."
$deployJson = az deployment group create `
    --resource-group $ResourceGroup `
    --template-file "infra/arm/azuredeploy.json" `
    --parameters projectPrefix=$ProjectPrefix location=$Location sqlAdminLogin=$SqlAdminLogin sqlAdminPassword=$SqlAdminPassword alertEmail=$AlertEmail `
    --output json | ConvertFrom-Json

$outputs = $deployJson.properties.outputs
$storageAccount = $outputs.storageAccountName.value
$sqlServerFqdn  = $outputs.sqlServerFqdn.value
$sqlServerName  = $sqlServerFqdn.Split('.')[0]
$sqlDb          = $outputs.sqlDatabaseName.value
$functionApp    = $outputs.functionAppName.value
$adfName        = $outputs.dataFactoryName.value
$logicAppName   = $outputs.logicAppName.value

Write-Host "[3/6] Assigning Storage Blob Data Contributor RBAC to ADF Managed Identity..."
$adfPrincipalId = az datafactory show --resource-group $ResourceGroup --factory-name $adfName --query "identity.principalId" -o tsv
$storageId = az storage account show --resource-group $ResourceGroup --name $storageAccount --query "id" -o tsv
az role assignment create `
    --assignee-object-id $adfPrincipalId `
    --assignee-principal-type ServicePrincipal `
    --role "Storage Blob Data Contributor" `
    --scope $storageId | Out-Null

Write-Host "[4/6] Staging dlis_etl + contracts and publishing Python 3.11 Azure Function '$functionApp'..."
$stagedPkg = "azure_function/dlis_etl"
$stagedContracts = "azure_function/contracts"
try {
    if (Test-Path $stagedPkg) { Remove-Item -Recurse -Force $stagedPkg }
    if (Test-Path $stagedContracts) { Remove-Item -Recurse -Force $stagedContracts }
    Copy-Item -Recurse -Force "src/dlis_etl" $stagedPkg
    New-Item -ItemType Directory -Force -Path $stagedContracts | Out-Null
    Copy-Item -Force "contracts/well_log_contract.yaml" "$stagedContracts/well_log_contract.yaml"

    Push-Location "azure_function"
    try {
        func azure functionapp publish $functionApp --python
        if ($LASTEXITCODE -ne 0) { throw "func publish exited with code $LASTEXITCODE" }
    } finally {
        Pop-Location
    }
} finally {
    if (Test-Path $stagedPkg) { Remove-Item -Recurse -Force $stagedPkg }
    if (Test-Path $stagedContracts) { Remove-Item -Recurse -Force $stagedContracts }
}

Write-Host "[5/6] Configuring Azure SQL firewall & applying DDL + SCD Type 2 stored procedures..."
$clientIp = (Invoke-RestMethod -Uri "https://api.ipify.org?format=text").Trim()
az sql server firewall-rule create `
    --resource-group $ResourceGroup `
    --server $sqlServerName `
    --name "AllowDeployClientIP" `
    --start-ip-address $clientIp `
    --end-ip-address $clientIp | Out-Null

if (Test-Path ".venv\Scripts\python.exe") {
    .venv\Scripts\python.exe scripts\apply_sql_ddl.py `
        --server $sqlServerFqdn `
        --database $sqlDb `
        --user $SqlAdminLogin `
        --password $SqlAdminPassword `
        "sql/01_schema.sql" "sql/02_stored_procedures.sql"
} elseif (Get-Command sqlcmd -ErrorAction SilentlyContinue) {
    sqlcmd -S $sqlServerFqdn -d $sqlDb -U $SqlAdminLogin -P $SqlAdminPassword -i "sql/01_schema.sql"
    sqlcmd -S $sqlServerFqdn -d $sqlDb -U $SqlAdminLogin -P $SqlAdminPassword -i "sql/02_stored_procedures.sql"
} else {
    throw "Neither .venv python (pymssql) nor sqlcmd found to execute SQL DDL."
}

Write-Host "[6/6] Deploying ADF Linked Services, Datasets, and Pipelines to '$adfName'..."
$funcKey = az functionapp keys list --name $functionApp --resource-group $ResourceGroup --query "functionKeys.default" -o tsv
az deployment group create `
    --resource-group $ResourceGroup `
    --template-file "infra/arm/adf/adf_arm_template.json" `
    --parameters factoryName=$adfName storageAccountName=$storageAccount sqlServerFqdn=$sqlServerFqdn sqlDatabaseName=$sqlDb sqlAdminLogin=$SqlAdminLogin sqlAdminPassword=$SqlAdminPassword functionAppUrl="https://$functionApp.azurewebsites.net" functionAppKey=$funcKey | Out-Null

az datafactory pipeline show --resource-group $ResourceGroup --factory-name $adfName --name "pl_dlis_well_log_etl" --query "name" -o tsv | Out-Null

$envSummary = @{
    resourceGroup   = $ResourceGroup
    location        = $Location
    storageAccount  = $storageAccount
    sqlServerFqdn   = $sqlServerFqdn
    sqlDatabase     = $sqlDb
    sqlAdminLogin   = $SqlAdminLogin
    sqlAdminPassword = $SqlAdminPassword
    functionApp     = $functionApp
    dataFactory     = $adfName
    logicApp        = $logicAppName
} | ConvertTo-Json
Set-Content -Path ".env.azure" -Value $envSummary -Encoding UTF8

Write-Host "Deployment complete! Resource metadata saved to .env.azure (gitignored)."
