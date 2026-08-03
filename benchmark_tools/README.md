# Scan2Sketch CAD benchmark generator

This directory is independent from the FreeCAD add-on runtime. The pilot parts
are original parametric fixtures released as CC0-1.0. Generated files go to the
ignored `build/benchmark-pilot` directory.

Run the complete generator and validation from PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File benchmark_tools/run_pilot.ps1
```

The first command creates exact STEP solids and continuous vector references.
The second command rasterizes those references with supersampling and creates
reproducible scanner-style variants. Neither command modifies FreeCAD itself.
