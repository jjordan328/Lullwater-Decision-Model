"""Transition rules: how one patch's condition changes from one year to the next.

Each function is one rule from docs/model_structure.md (approved by Jack, 2026-11-15).
Arguments named after parameters take values from data/parameters.csv.
Cover values are percent of patch area (0-100).
"""


def clamp_percent(value: float) -> float:
    """Keep a cover value between 0% and 100%."""
    return min(max(value, 0.0), 100.0)


# M1 Invasive cover

def invasive_spread(cover: float, growth_rate: float, max_cover: float) -> float:
    """Invasive cover grows fastest at middle values and levels off at max_cover (logistic growth)."""
    return clamp_percent(cover + growth_rate * cover * (1 - cover / max_cover))


def invasive_removal(cover: float, efficacy: float) -> float:
    """A removal treatment takes away a fixed fraction (efficacy) of the invasive cover present."""
    return clamp_percent(cover * (1 - efficacy))


# M2 Native canopy cover

def canopy_background_change(canopy: float, invasive: float, base_change: float,
                             loss_per_10pct_invasive: float) -> float:
    """Canopy changes by a fixed amount per year, minus a penalty for every 10% of invasive cover."""
    return clamp_percent(canopy + base_change - loss_per_10pct_invasive * (invasive / 10))


def planted_surviving_share(years_since_planting: int, survival_y1: float, survival_annual: float) -> float:
    """Share of planted trees still alive: first-year survival, then a constant annual survival rate."""
    if years_since_planting < 1:
        return 1.0
    return survival_y1 * survival_annual ** (years_since_planting - 1)


def planted_canopy_gain(years_since_planting: int, years_to_canopy: float, growth_planted: float,
                        surviving_share: float) -> float:
    """Extra canopy (percentage points this year) from plantings, starting once they are established."""
    if years_since_planting < years_to_canopy:
        return 0.0
    return growth_planted * surviving_share
