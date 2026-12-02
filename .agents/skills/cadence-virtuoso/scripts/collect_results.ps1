
param(
    [Parameter(Mandatory = $true)]
    [string]$RemoteFile,

    [Parameter(Mandatory = $true)]
    [string]$LocalDirectory
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $LocalDirectory -PathType Container)) {
    New-Item -ItemType Directory -Force -Path $LocalDirectory | Out-Null
}

$FileName = ($RemoteFile -split '/')[-1]
$LocalPath = Join-Path $LocalDirectory $FileName
$RemoteSource = "cadence-rhel:$RemoteFile"

& scp -- $RemoteSource $LocalPath

if ($LASTEXITCODE -ne 0) {
    throw "SCP download failed with exit code $LASTEXITCODE"
}

Write-Output "Download successful: $RemoteSource -> $LocalPath"
