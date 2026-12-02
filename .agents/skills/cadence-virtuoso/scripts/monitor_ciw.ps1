
param(
    [string]$RemoteLog = "/home/work/CDS.log",
    [string]$LocalLog = ".\collected\ciw_monitor.log"
)

$ErrorActionPreference = "Stop"

$LocalDirectory = Split-Path -Parent $LocalLog

if (-not (Test-Path -LiteralPath $LocalDirectory)) {
    New-Item -ItemType Directory -Force -Path $LocalDirectory | Out-Null
}

Write-Host "Starting Cadence CIW monitor..."
Write-Host "Remote log: $RemoteLog"
Write-Host "Local log:  $LocalLog"
Write-Host "Press Ctrl+C to stop."
Write-Host ""

try {
    & ssh cadence-rhel "tail -n 0 -f '$RemoteLog'" |
        ForEach-Object {
            $line = $_

            $line | Tee-Object -FilePath $LocalLog -Append

            if ($line -match '\\o.*(ERROR|FATAL|FAILED)' ) {
                Write-Host "[ERROR DETECTED] $line" -ForegroundColor Red
            }
            elseif ($line -match '(?i)warning|warn') {
                Write-Host "[WARNING DETECTED] $line" -ForegroundColor Yellow
            }
        }
}
finally {
    Write-Host "`nCIW monitor stopped."
}
