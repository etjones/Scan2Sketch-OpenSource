[CmdletBinding()]
param(
    [string]$UserAppDataDir = "$env:APPDATA\FreeCAD\v1-1",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$modRoot = Join-Path $UserAppDataDir "Mod"
$target = Join-Path $modRoot "Scan2Sketch"

New-Item -ItemType Directory -Path $modRoot -Force | Out-Null
if (Test-Path -LiteralPath $target) {
    $existing = Get-Item -LiteralPath $target -Force
    $sameTarget = $existing.LinkType -eq "Junction" -and (
        (Resolve-Path $existing.Target).Path -eq $projectRoot
    )
    if ($sameTarget) {
        Write-Output "Scan2Sketch ist bereits korrekt installiert: $target"
        exit 0
    }
    if (-not $Force) {
        throw "Ziel existiert bereits und gehört nicht zu dieser Installation: $target"
    }
    if (-not $existing.LinkType) {
        throw "Sicherheitsstopp: Ein echter Ordner wird nicht automatisch entfernt: $target"
    }
    [System.IO.Directory]::Delete($target)
}

New-Item -ItemType Junction -Path $target -Target $projectRoot | Out-Null
$installed = Get-Item -LiteralPath $target -Force
if ($installed.LinkType -ne "Junction") {
    throw "Installation wurde nicht als Verzeichnislink angelegt."
}
Write-Output "Scan2Sketch Benutzer-Add-on installiert: $target -> $projectRoot"
