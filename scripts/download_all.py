"""Run every data download script in order (boundary first, since the others depend on it).

eBird is skipped unless EBIRD_API_KEY is set; lidar tiles are listed but not downloaded.

Run: python scripts/download_all.py
"""

import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = [
    "download_boundary.py",
    "download_osm_features.py",
    "download_3dep_dem.py",
    "download_3dep_lidar.py",
    "download_nlcd.py",
    "download_soils.py",
    "download_nhd.py",
    "download_inaturalist.py",
    "download_ebird.py",
]


def main():
    here = Path(__file__).parent
    failed = []
    for script in SCRIPTS:
        if script == "download_ebird.py" and not os.environ.get("EBIRD_API_KEY"):
            print(f"\n=== {script}: skipped (EBIRD_API_KEY not set)")
            continue
        print(f"\n=== {script}")
        if subprocess.run([sys.executable, str(here / script)]).returncode != 0:
            failed.append(script)
            if script == "download_boundary.py":
                sys.exit("Boundary download failed; the other scripts need it.")
    print("\nAll downloads finished." if not failed else f"\nFailed: {failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
