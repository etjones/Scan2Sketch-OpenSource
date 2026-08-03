[CmdletBinding()]
param(
    [string]$UserAppDataDir = "$env:APPDATA\FreeCAD\v1-1",
    [switch]$Force,
    [switch]$Copy,
    [switch]$SkipRuntime,
    [switch]$FullVision,
    [ValidateSet("cpu", "cuda")]
    [string]$VisionAccelerator = "cpu",
    [string]$FreeCADPython = ""
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$modRoot = Join-Path $UserAppDataDir "Mod"
$target = Join-Path $modRoot "Scan2Sketch"

if ($Copy -and $SkipRuntime) {
    throw "Safety stop: -Copy and -SkipRuntime together would create an installation without image analysis. Use development-link mode for fast local updates."
}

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

function Get-VerifiedModel([string]$Uri, [string]$Destination, [string]$Sha256) {
    New-Item -ItemType Directory -Path (Split-Path -Parent $Destination) -Force | Out-Null
    if ((Test-Path -LiteralPath $Destination) -and
        ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -eq $Sha256)) {
        return
    }
    Write-Output "Downloading verified model: $(Split-Path -Leaf $Destination)"
    Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $Destination
    $actual = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash
    if ($actual -ne $Sha256) {
        Remove-Item -LiteralPath $Destination -Force
        throw "Model checksum mismatch for $(Split-Path -Leaf $Destination)."
    }
}

function Install-FullVisionRuntime([string]$InstallRoot) {
    if ($SkipRuntime -or -not $FullVision) { return }
    $basePython = Find-FreeCADPython
    $runtime = Join-Path $InstallRoot ".venv-sam"
    $absoluteRuntime = [System.IO.Path]::GetFullPath($runtime)
    if ($absoluteRuntime.Length -gt 105) {
        throw "The installation path is too long for PyTorch on Windows ($($absoluteRuntime.Length) characters). Move the unpacked release to a shorter folder or use the normal FreeCAD user folder."
    }
    $helperPython = Join-Path $runtime "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $helperPython)) {
        Write-Output "Creating the isolated Scan2Sketch full-vision runtime..."
        & $basePython -m venv --without-pip $runtime
        if ($LASTEXITCODE -ne 0) { throw "Could not create the full-vision runtime." }
    }
    if ($VisionAccelerator -eq "cuda") {
        Write-Output "Installing optional NVIDIA CUDA vision packages locally (download is large)..."
        & $basePython -m pip --python $helperPython install --disable-pip-version-check `
            torch==2.5.1+cu121 torchvision==0.20.1+cu121 `
            --index-url https://download.pytorch.org/whl/cu121
    } else {
        Write-Output "Installing portable CPU vision packages locally (download is large)..."
        & $basePython -m pip --python $helperPython install --disable-pip-version-check `
            torch==2.5.1+cpu torchvision==0.20.1+cpu `
            --index-url https://download.pytorch.org/whl/cpu
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Could not install the $VisionAccelerator vision packages. The existing FreeCAD installation was not modified."
    }
    & $basePython -m pip --python $helperPython install --disable-pip-version-check `
        -r (Join-Path $InstallRoot "requirements-sam-spike.txt")
    if ($LASTEXITCODE -ne 0) { throw "Could not install SAM/HQ-SAM." }

    $models = Join-Path $InstallRoot "build\models"
    Get-VerifiedModel `
        "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth" `
        (Join-Path $models "sam_vit_b_01ec64.pth") `
        "EC2DF62732614E57411CDCF32A23FFDF28910380D03139EE0F4FCBE91EB8C912"
    Get-VerifiedModel `
        "https://huggingface.co/lkeab/hq-sam/resolve/main/sam_hq_vit_tiny.pth" `
        (Join-Path $models "sam_hq_vit_tiny.pth") `
        "0F32C075CCDD870AE54DB2F7630E7A0878EDE5A2B06D05D6FE02C65A82FB7196"
    & $helperPython (Join-Path $InstallRoot "scripts\probe_helper_environment.py") | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "The full-vision runtime failed validation." }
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
      "README.md", "INSTALL.md", "INSTALL_DE.md", "UNINSTALL.md", "UNINSTALL_DE.md",
      "requirements-opencv-spike.txt", "requirements-sam-spike.txt") | ForEach-Object {
        Copy-Item -LiteralPath (Join-Path $projectRoot $_) -Destination $target
    }
    @("scan2sketch", "scripts") | ForEach-Object {
        Copy-Item -LiteralPath (Join-Path $projectRoot $_) -Destination $target -Recurse
    }
    Install-HelperRuntime $target
    Install-FullVisionRuntime $target
    Write-Output "Scan2Sketch installed for the current user: $target"
} else {
    if (Test-Path -LiteralPath $target) {
        $existing = Get-Item -LiteralPath $target -Force
        $sameTarget = $existing.LinkType -eq "Junction" -and (
            (Resolve-Path $existing.Target).Path -eq $projectRoot
        )
        if (-not $sameTarget) {
            if (-not $Force) { throw "Another installation exists at $target." }
            if ($existing.LinkType) {
                [System.IO.Directory]::Delete($target)
            } elseif (Test-Scan2SketchFolder $target) {
                Remove-Item -LiteralPath $target -Recurse -Force
            } else {
                throw "Safety stop: the existing folder is not a verified Scan2Sketch installation: $target"
            }
        }
    }
    if (-not (Test-Path -LiteralPath $target)) {
        New-Item -ItemType Junction -Path $target -Target $projectRoot | Out-Null
    }
    Install-HelperRuntime $projectRoot
    Install-FullVisionRuntime $projectRoot
    Write-Output "Scan2Sketch development link installed: $target -> $projectRoot"
}

Write-Output "Restart FreeCAD, then select the Scan2Sketch workbench."
