param(
    [string]$BaseUrl = "http://127.0.0.1:18000",
    [int]$RequestCount = 100
)

$ErrorActionPreference = "Stop"
$durations = [System.Collections.Generic.List[double]]::new()
$failures = 0

for ($i = 0; $i -lt $RequestCount; $i++) {
    $started = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/health/live"
        if ($response.StatusCode -ne 200) {
            $failures++
        }
    }
    catch {
        $failures++
    }
    finally {
        $started.Stop()
        $durations.Add($started.Elapsed.TotalMilliseconds)
    }
}

$sorted = $durations | Sort-Object
$p95Index = [Math]::Ceiling($sorted.Count * 0.95) - 1
$p95 = [Math]::Round($sorted[$p95Index], 2)
$average = [Math]::Round(($durations | Measure-Object -Average).Average, 2)

[PSCustomObject]@{
    requests = $RequestCount
    failures = $failures
    average_ms = $average
    p95_ms = $p95
}|ConvertTo-Json
