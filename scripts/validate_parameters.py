"""Validate data/parameters.csv and list any placeholder parameters.

Run: python scripts/validate_parameters.py
"""

import sys

from lullwater.params import PARAMS_PATH, load_parameters, placeholder_ids, validate_parameters

params = load_parameters()
problems = validate_parameters(params)
if problems:
    print(f"{PARAMS_PATH}: {len(problems)} problem(s)")
    for p in problems:
        print(f"  - {p}")
    sys.exit(1)
print(f"{PARAMS_PATH}: OK ({len(params)} parameters)")
placeholders = placeholder_ids(params)
if placeholders:
    print(f"WARNING: {len(placeholders)} placeholder parameter(s) need a real source: {placeholders}")
