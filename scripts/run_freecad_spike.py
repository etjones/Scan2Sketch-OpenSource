"""FreeCADCmd executes scripts with a non-standard __name__; explicit wrapper."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_spike import main

main()
