param(
    [Parameter(Mandatory=$true)][string]$Command,
    [int]$SleepSeconds = 900
)

while ($true) {
    Write-Host "[run_loop] Executing: $Command"
    Invoke-Expression $Command
    $code = $LASTEXITCODE
    if ($code -eq 0) {
        Write-Host "[run_loop] Completed with exit code 0."
        exit 0
    }
    if ($code -eq 75) {
        Write-Host "[run_loop] Hit daily cap (exit 75). Sleeping $SleepSeconds seconds before resuming..."
        Start-Sleep -Seconds $SleepSeconds
        continue
    }
    Write-Host "[run_loop] Failed with exit code $code. Stopping."
    exit $code
}
