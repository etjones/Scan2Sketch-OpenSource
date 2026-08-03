$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$freecad = "C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe"
if (-not (Test-Path $freecad)) {
    throw "FreeCADCmd 1.1 was not found at $freecad"
}
$script = "benchmark_tools/generate_cad.py"
$pythonCommand = "p=r'$script'; exec(compile(open(p,encoding='utf-8').read(),p,'exec'),{'__file__':p,'__name__':'__main__'})`nexit()"
Push-Location $root
try {
    $pythonCommand | & $freecad -c -u build/benchmark-user.cfg -s build/benchmark-system.cfg
    & .venv-opencv/Scripts/python.exe benchmark_tools/generate_images.py
    & .venv-opencv/Scripts/python.exe benchmark_tools/validate_pilot.py
    & .venv-opencv/Scripts/python.exe benchmark_tools/make_overview.py
} finally {
    Pop-Location
}
