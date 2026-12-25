param(
    [string]$OutputDirectory = ".\backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$output = Join-Path $OutputDirectory "amf-$timestamp.dump"
docker compose exec -T postgres pg_dump -U amf -d amf -Fc -f /tmp/amf-backup.dump
if ($LASTEXITCODE -ne 0) {
    throw "Database backup failed"
}
docker compose cp postgres:/tmp/amf-backup.dump $output
if ($LASTEXITCODE -ne 0) {
    throw "Database backup copy failed"
}
docker compose exec -T postgres rm -f /tmp/amf-backup.dump
Write-Output $output
