[CmdletBinding()]
param([string]$UserAppDataDir = "$env:APPDATA\FreeCAD\v1-1")

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$target = Join-Path (Join-Path $UserAppDataDir "Mod") "Scan2Sketch"
if (-not (Test-Path -LiteralPath $target)) {
    Write-Output "Scan2Sketch Benutzer-Add-on ist nicht installiert."
    exit 0
}
$installed = Get-Item -LiteralPath $target -Force
if ($installed.LinkType -ne "Junction") {
    throw "Sicherheitsstopp: $target ist kein Verzeichnislink und wird nicht entfernt."
}
if ((Resolve-Path $installed.Target).Path -ne $projectRoot) {
    throw "Sicherheitsstopp: Der Link zeigt nicht auf dieses Scan2Sketch-Projekt."
}
[System.IO.Directory]::Delete($target)
Write-Output "Scan2Sketch Benutzer-Add-on-Link entfernt. FreeCAD selbst blieb unverändert."
