"""Validate the patches layer of data/processed/lullwater.gpkg.

Run: python scripts/validate_gpkg.py
"""

import sys

from lullwater.db import GPKG_PATH, load_patches, validate_patches

patches = load_patches()
problems = validate_patches(patches)
if problems:
    print(f"{GPKG_PATH}: {len(problems)} problem(s)")
    for p in problems:
        print(f"  - {p}")
    sys.exit(1)
print(f"{GPKG_PATH}: OK ({len(patches)} patches)")
