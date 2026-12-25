param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [switch]$MaintenanceConfirmed
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}
if (-not $MaintenanceConfirmed) {
    throw "Database restore requires -MaintenanceConfirmed after confirming the write pause"
}

docker compose stop api worker scheduler
if ($LASTEXITCODE -ne 0) {
    throw "Failed to stop write-capable AMF services"
}

docker compose cp $BackupFile postgres:/tmp/amf-restore.dump
if ($LASTEXITCODE -ne 0) {
    throw "Backup upload failed"
}

docker compose exec -T postgres pg_restore -U amf -d amf --clean --if-exists /tmp/amf-restore.dump
if ($LASTEXITCODE -ne 0) {
    throw "Database restore failed"
}

docker compose exec -T postgres rm -f /tmp/amf-restore.dump
docker compose run --rm migrate
if ($LASTEXITCODE -ne 0) {
    throw "Migration validation failed after database restore"
}
docker compose start api
if ($LASTEXITCODE -ne 0) {
    throw "Failed to restart the AMF API after database restore"
}
Write-Output "Database restore completed"
