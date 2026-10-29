"""Create data/processed/lullwater.gpkg with an empty patches layer.

Run: python scripts/create_empty_gpkg.py [--force]
"""

import sys

from lullwater.db import GPKG_PATH, empty_patches, save_patches

if GPKG_PATH.exists() and "--force" not in sys.argv:
    sys.exit(f"{GPKG_PATH} already exists. Re-run with --force to replace its patches layer.")

save_patches(empty_patches())
print(f"Created {GPKG_PATH} (empty 'patches' layer).")
