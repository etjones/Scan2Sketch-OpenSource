[CmdletBinding()]
param(
    [string]$UserAppDataDir = "$env:APPDATA\FreeCAD\v1-1",
    [switch]$Force,
    [switch]$Copy,
    [switch]$SkipRuntime,
    [string]$FreeCADPython = ""
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$modRoot = Join-Path $UserAppDataDir "Mod"
$target = Join-Path $modRoot "Scan2Sketch"

function Test-Scan2SketchFolder([string]$Path) {
    $metadata = Join-Path $Path "package.xml"
    if (-not (Test-Path -LiteralPath $metadata)) { return $false }
    return (Get-Content -Raw -LiteralPath $metadata) -match "<name>Scan2Sketch</name>"
}

function Find-FreeCADPython {
    if ($FreeCADPython) {
        if (-not (Test-Path -LiteralPath $FreeCADPython)) {
            throw "FreeCAD Python was not found: $FreeCADPython"
        }
        return (Resolve-Path -LiteralPath $FreeCADPython).Path
    }

    $candidates = @(
        (Join-Path $env:ProgramFiles "FreeCAD 1.1\bin\python.exe"),
        (Join-Path $env:ProgramFiles "FreeCAD 1.0\bin\python.exe")
    )
    $candidates += Get-ChildItem -Path $env:ProgramFiles -Directory -Filter "FreeCAD*" `
        -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName "bin\python.exe" }

    $found = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $found) {
        throw "FreeCAD Python was not found. Install FreeCAD 1.1 or pass -FreeCADPython explicitly."
    }
    return (Resolve-Path -LiteralPath $found).Path
}

function Install-HelperRuntime([string]$InstallRoot) {
    if ($SkipRuntime) { return }
    $basePython = Find-FreeCADPython
    $runtime = Join-Path $InstallRoot ".venv-opencv"
    $helperPython = Join-Path $runtime "Scripts\python.exe"
    $requirements = Join-Path $InstallRoot "requirements-opencv-spike.txt"
    $probe = Join-Path $InstallRoot "scripts\probe_helper_environment.py"

    if (-not (Test-Path -LiteralPath $helperPython)) {
        Write-Output "Creating the isolated Scan2Sketch image-analysis runtime..."
        & $basePython -m venv --without-pip $runtime
        if ($LASTEXITCODE -ne 0) { throw "Could not create the isolated helper runtime." }
    }

    Write-Output "Installing image-analysis packages locally (this can take a few minutes)..."
    & $basePython -m pip --python $helperPython install --disable-pip-version-check -r $requirements
    if ($LASTEXITCODE -ne 0) { throw "Could not install the image-analysis packages." }
    & $helperPython $probe | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "The isolated image-analysis runtime failed its validation." }
}

New-Item -ItemType Directory -Path $modRoot -Force | Out-Null

if ($Copy) {
    if (Test-Path -LiteralPath $target) {
        $existing = Get-Item -LiteralPath $target -Force
        if (-not $Force) {
            throw "Scan2Sketch already exists at $target. Run the release installer again with -Force to update it."
        }
        if ($existing.LinkType -eq "Junction") {
            [System.IO.Directory]::Delete($target)
        } elseif (Test-Scan2SketchFolder $target) {
            Remove-Item -LiteralPath $target -Recurse -Force
        } else {
            throw "Safety stop: the existing folder is not a verified Scan2Sketch installation: $target"
        }
    }

    New-Item -ItemType Directory -Path $target -Force | Out-Null
    @("Init.py", "InitGui.py", "package.xml", "LICENSE", "THIRD_PARTY_NOTICES.md",
      "requirements-opencv-spike.txt") | ForEach-Object {
        Copy-Item -LiteralPath (Join-Path $projectRoot $_) -Destination $target
    }
    @("scan2sketch", "scripts") | ForEach-Object {
        Copy-Item -LiteralPath (Join-Path $projectRoot $_) -Destination $target -Recurse
    }
    Install-HelperRuntime $target
    Write-Output "Scan2Sketch installed for the current user: $target"
} else {
    if (Test-Path -LiteralPath $target) {
        $existing = Get-Item -LiteralPath $target -Force
        $sameTarget = $existing.LinkType -eq "Junction" -and (
            (Resolve-Path $existing.Target).Path -eq $projectRoot
        )
        if (-not $sameTarget) {
            if (-not $Force) { throw "Another installation exists at $target." }
            if (-not $existing.LinkType) {
                throw "Safety stop: a real directory is not removed in development-link mode."
            }
            [System.IO.Directory]::Delete($target)
        }
    }
    if (-not (Test-Path -LiteralPath $target)) {
        New-Item -ItemType Junction -Path $target -Target $projectRoot | Out-Null
    }
    Install-HelperRuntime $projectRoot
    Write-Output "Scan2Sketch development link installed: $target -> $projectRoot"
}

Write-Output "Restart FreeCAD, then select the Scan2Sketch workbench."
