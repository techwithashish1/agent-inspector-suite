param(
    [string]$PythonExe = "python.exe"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $RepoRoot

try {
    & $PythonExe -m pip wheel . --no-deps --wheel-dir .\dist

    $wheel = Get-ChildItem .\dist\agent_inspector_sdk-*.whl |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1

    if (-not $wheel) {
        throw "Wheel build completed but no wheel file was found in dist/."
    }

    Write-Output "Built wheel: $($wheel.FullName)"
}
finally {
    Pop-Location
}
