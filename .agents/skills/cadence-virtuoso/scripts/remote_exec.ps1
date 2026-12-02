
param(
    [Parameter(Mandatory = $true)]
    [string]$Command
)

$ErrorActionPreference = "Stop"

try {
    $result = & ssh cadence-rhel $Command 2>&1
    $exitCode = $LASTEXITCODE

    Write-Output $result

    if ($exitCode -ne 0) {
        throw "Remote command failed with exit code $exitCode"
    }
}
catch {
    Write-Error "SSH execution error: $_"
    exit 1
}
