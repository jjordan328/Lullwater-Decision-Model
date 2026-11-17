"""Emory sustainability goals that bear on Lullwater, and what each plan does for them.

The goal list (data/emory_goals.csv) was compiled by Claude on 2026-11-17 from Emory Office of Sustainability
Initiatives pages and Emory News; the links between goals and the model are a draft for Jack's review.
"""

import pandas as pd

from lullwater.canopy import FOREST_HABITATS
from lullwater.db import PROJECT_ROOT
from lullwater.interventions import Scenario

GOALS_PATH = PROJECT_ROOT / "data" / "emory_goals.csv"
M2_PER_ACRE = 4046.8564224
TURF_HABITATS = {"turf"}
TURF_REDUCTION_TARGET = 0.15  # G6: reduce turf grass by 15 percent


def load_goals() -> pd.DataFrame:
    """The goal table."""
    return pd.read_csv(GOALS_PATH)


def forest_acres(patches) -> float:
    """Acres of forest patches in the preserve."""
    return float(patches.loc[patches["habitat_type"].isin(FOREST_HABITATS), "area_m2"].sum() / M2_PER_ACRE)


def forest_cleared(patches, scenario: Scenario) -> tuple[float, float]:
    """Acres of forest a plan clears of invasives, and that as a share of all Lullwater forest (G2)."""
    cleared = {pid for a in scenario.actions if a.intervention_id == "I1" for pid in a.patch_ids}
    sel = patches["habitat_type"].isin(FOREST_HABITATS) & patches["patch_id"].isin(cleared)
    acres = float(patches.loc[sel, "area_m2"].sum() / M2_PER_ACRE)
    total = forest_acres(patches)
    return acres, acres / total if total else 0.0


def turf_acres(patches) -> tuple[float, float]:
    """Acres of mown turf in the preserve, and the acres a 15% reduction would convert (G6)."""
    acres = float(patches.loc[patches["habitat_type"].isin(TURF_HABITATS), "area_m2"].sum() / M2_PER_ACRE)
    return acres, acres * TURF_REDUCTION_TARGET


def canopy_change(summary: pd.DataFrame, horizon: int) -> pd.Series:
    """Most likely change in preserve tree canopy (points) from today to the final year, per plan (G1)."""
    c = summary[summary["metric"] == "canopy_pct"].pivot(index="scenario", columns="year", values="median")
    return c[horizon] - c[0]
