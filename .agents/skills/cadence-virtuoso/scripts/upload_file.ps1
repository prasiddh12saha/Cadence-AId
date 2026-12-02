
param(
    [Parameter(Mandatory = $true)]
    [string]$LocalFile,

    [Parameter(Mandatory = $true)]
    [string]$RemoteDirectory
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $LocalFile -PathType Leaf)) {
    throw "Local file not found: $LocalFile"
}

$RemotePath = $RemoteDirectory.TrimEnd('/') + "/"
$RemoteTarget = "cadence-rhel:$RemotePath"

& scp -- $LocalFile $RemoteTarget

if ($LASTEXITCODE -ne 0) {
    throw "SCP upload failed with exit code $LASTEXITCODE"
}

Write-Output "Upload successful: $LocalFile -> $RemoteTarget"
