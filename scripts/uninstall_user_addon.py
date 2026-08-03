"""Per-user Scan2Sketch uninstaller for macOS and Linux.

Mirrors scripts/uninstall_user_addon.ps1. On Windows use that script instead.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from install_user_addon import default_user_appdata_dir, is_scan2sketch_folder


def main(argv=None):
    if os.name == "nt":
        raise SystemExit("On Windows use scripts/uninstall_user_addon.ps1.")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--user-appdata-dir", default=str(default_user_appdata_dir()),
        help="FreeCAD user application-data directory (contains Mod)",
    )
    options = parser.parse_args(argv)
    target = Path(options.user_appdata_dir).expanduser() / "Mod" / "Scan2Sketch"
    if not target.exists() and not target.is_symlink():
        print("Scan2Sketch is not installed for this user.")
        return
    if target.is_symlink():
        target.unlink()
    elif is_scan2sketch_folder(target):
        shutil.rmtree(target)
    else:
        raise SystemExit(
            f"Safety stop: {target} is not a verified Scan2Sketch installation."
        )
    print("Scan2Sketch was removed. FreeCAD program files were not changed.")


if __name__ == "__main__":
    main()
