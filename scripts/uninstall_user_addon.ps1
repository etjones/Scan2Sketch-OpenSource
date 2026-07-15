[CmdletBinding()]
param([string]$UserAppDataDir = "$env:APPDATA\FreeCAD\v1-1")

$ErrorActionPreference = "Stop"
$target = Join-Path (Join-Path $UserAppDataDir "Mod") "Scan2Sketch"
if (-not (Test-Path -LiteralPath $target)) {
    Write-Output "Scan2Sketch is not installed for this user."
    exit 0
}

$installed = Get-Item -LiteralPath $target -Force
if ($installed.LinkType -eq "Junction") {
    [System.IO.Directory]::Delete($target)
} else {
    $metadata = Join-Path $target "package.xml"
    if (-not (Test-Path -LiteralPath $metadata) -or
        (Get-Content -Raw -LiteralPath $metadata) -notmatch "<name>Scan2Sketch</name>") {
        throw "Safety stop: $target is not a verified Scan2Sketch installation."
    }
    Remove-Item -LiteralPath $target -Recurse -Force
}
Write-Output "Scan2Sketch was removed. FreeCAD program files were not changed."
