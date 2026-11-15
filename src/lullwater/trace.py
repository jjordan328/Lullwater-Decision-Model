"""Turn a scanned, coloured zone map into labelled zones: classify pixels by legend colour, then clean up."""

import numpy as np
from rasterio.features import sieve

UNKNOWN = 0


def classify_by_colour(image: np.ndarray, palette: dict[int, tuple], max_distance: float) -> np.ndarray:
    """Label each pixel with the palette entry whose RGB colour is nearest, or UNKNOWN if none is within max_distance.

    image is (rows, cols, 3); palette maps label (int > 0) to an (R, G, B) colour.
    Lines, text, and other marks that don't match any legend colour come out as UNKNOWN.
    """
    labels = np.array(list(palette.keys()))
    colours = np.array(list(palette.values()), dtype=float)
    distance = np.sqrt(((image[:, :, None, :].astype(float) - colours[None, None]) ** 2).sum(axis=3))
    nearest = distance.argmin(axis=2)
    result = labels[nearest]
    result[distance.min(axis=2) > max_distance] = UNKNOWN
    return result.astype(np.int32)


def fill_unknown(labels: np.ndarray, region: np.ndarray, max_iterations: int = 200) -> np.ndarray:
    """Fill UNKNOWN pixels inside region with the most common label among their 8 neighbours, repeating until full."""
    result = labels.copy()
    result[~region] = UNKNOWN
    classes = [c for c in np.unique(result) if c != UNKNOWN]
    for _ in range(max_iterations):
        todo = region & (result == UNKNOWN)
        if not todo.any():
            break
        padded = np.pad(result, 1)
        counts = np.zeros((len(classes),) + result.shape, dtype=np.int32)
        for k, c in enumerate(classes):
            match = (padded == c).astype(np.int32)
            counts[k] = sum(match[1 + dy:1 + dy + result.shape[0], 1 + dx:1 + dx + result.shape[1]]
                            for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0))
        best = np.array(classes)[counts.argmax(axis=0)]
        can_fill = todo & (counts.max(axis=0) > 0)
        result[can_fill] = best[can_fill]
    return result


def _shift_all(mask: np.ndarray, op) -> np.ndarray:
    """Combine a mask with its 8 one-pixel shifts using op (np.logical_and = erode, np.logical_or = dilate)."""
    padded = np.pad(mask, 1, constant_values=False)
    out = mask.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            out = op(out, padded[1 + dy:1 + dy + mask.shape[0], 1 + dx:1 + dx + mask.shape[1]])
    return out


def remove_thin(labels: np.ndarray, radius: int) -> np.ndarray:
    """Set pixels to UNKNOWN where their zone is narrower than about 2*radius+1 pixels (drawn lines, labels).

    This is a morphological opening per class: shrink each zone by `radius` pixels, grow it back,
    and drop whatever didn't survive. Wide zones come back unchanged; thin lines vanish.
    """
    result = labels.copy()
    for c in np.unique(labels):
        if c == UNKNOWN:
            continue
        mask = labels == c
        opened = mask
        for _ in range(radius):
            opened = _shift_all(opened, np.logical_and)
        for _ in range(radius):
            opened = _shift_all(opened, np.logical_or)
        result[mask & ~opened] = UNKNOWN
    return result


def remove_specks(labels: np.ndarray, region: np.ndarray, min_pixels: int) -> np.ndarray:
    """Merge connected groups smaller than min_pixels into the surrounding zone (GDAL sieve)."""
    cleaned = sieve(labels.astype(np.int32), size=min_pixels, connectivity=8, mask=region.astype(np.uint8))
    cleaned[~region] = UNKNOWN
    return cleaned
