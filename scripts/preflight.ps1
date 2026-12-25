param(
    [switch]$StartStack
)

$ErrorActionPreference = "Stop"

if (-not $env:POSTGRES_PASSWORD) {
    throw "POSTGRES_PASSWORD is required"
}
if (-not $env:REDIS_PASSWORD) {
    throw "REDIS_PASSWORD is required"
}

docker compose config --quiet
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose configuration validation failed"
}

if ($StartStack) {
    docker compose up -d --build postgres redis migrate api
    if ($LASTEXITCODE -ne 0) {
        throw "AMF stack startup failed"
    }

    for ($attempt = 1; $attempt -le 30; $attempt++) {
        try {
            $live = Invoke-RestMethod -Uri "http://127.0.0.1:18000/health/live" -TimeoutSec 3
            $ready = Invoke-RestMethod -Uri "http://127.0.0.1:18000/health/ready" -TimeoutSec 3
            if ($live.status -eq "ok" -and $ready.status -eq "ok") {
                Write-Output "AMF preflight passed"
                return
            }
        }
        catch {
        }
        Start-Sleep -Seconds 2
    }

    throw "AMF health probes did not become ready"
}

Write-Output "AMF preflight configuration passed"
