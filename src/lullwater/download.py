"""Shared helpers for the data download scripts: HTTP fetch, area of interest, and provenance manifests."""

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd

from lullwater.db import PROJECT_CRS, PROJECT_ROOT, US_SURVEY_FOOT_M

RAW_DIR = PROJECT_ROOT / "data" / "raw"
BOUNDARY_PATH = RAW_DIR / "osm" / "lullwater_boundary.geojson"

# Network errors worth retrying: HTTP errors, timeouts, and dropped connections.
RETRYABLE_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)

# Identify ourselves to public APIs (Nominatim and Overpass require a real User-Agent).
USER_AGENT = "lullwater-model/0.1 (Emory University student research project)"

# How far past the preserve boundary to download data, in metres. This only sets the
# download extent; clipping to the preserve happens later in processing.
DEFAULT_BUFFER_M = 250


def retry_wait(err: Exception, attempt: int) -> int:
    """Seconds to wait before retrying: longer when the server says we are sending too many requests (HTTP 429)."""
    if isinstance(err, urllib.error.HTTPError) and err.code == 429:
        retry_after = err.headers.get("Retry-After") if err.headers else None
        return int(retry_after) if retry_after and retry_after.isdigit() else 60 * attempt
    return 10 * attempt


def fetch(url: str, dest: Path, params: dict | None = None, data: bytes | None = None,
          headers: dict | None = None, retries: int = 3, timeout: int = 180) -> Path:
    """Download url (GET, or POST if data is given) to dest, retrying on network errors."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, data=data, headers=request_headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                dest.write_bytes(response.read())
            return dest
        except RETRYABLE_ERRORS as err:
            if attempt == retries:
                raise RuntimeError(f"failed to download {url}: {err}") from err
            wait = retry_wait(err, attempt)
            print(f"  download failed ({err}); retrying in {wait}s")
            time.sleep(wait)


def fetch_json(url: str, params: dict | None = None, data: bytes | None = None,
               headers: dict | None = None, retries: int = 3, timeout: int = 180):
    """Fetch url and return the parsed JSON response (not saved to disk)."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, data=data, headers=request_headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read())
        except RETRYABLE_ERRORS as err:
            if attempt == retries:
                raise RuntimeError(f"failed to fetch {url}: {err}") from err
            wait = retry_wait(err, attempt)
            print(f"  request failed ({err}); retrying in {wait}s")
            time.sleep(wait)


def sha256(path: Path) -> str:
    """Return the SHA-256 checksum of a file."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record_download(path: Path, source: str, url: str, notes: str = "") -> None:
    """Add an entry for a downloaded file to MANIFEST.json in its folder (where, when, checksum)."""
    manifest_path = path.parent / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    manifest = [entry for entry in manifest if entry["file"] != path.name]  # replace older entry
    manifest.append({
        "file": path.name,
        "source": source,
        "url": url,
        "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "notes": notes,
    })
    manifest.sort(key=lambda entry: entry["file"])
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")


def load_boundary(path: Path = BOUNDARY_PATH) -> gpd.GeoDataFrame:
    """Load the preserve boundary (run scripts/download_boundary.py first)."""
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run: python scripts/download_boundary.py")
    return gpd.read_file(path)


def buffered_extent(boundary: gpd.GeoDataFrame, buffer_m: float = DEFAULT_BUFFER_M) -> gpd.GeoSeries:
    """Return the boundary buffered by buffer_m metres, as one geometry in the project CRS."""
    buffer_ft = buffer_m / US_SURVEY_FOOT_M
    return gpd.GeoSeries([boundary.to_crs(PROJECT_CRS).union_all().buffer(buffer_ft)], crs=PROJECT_CRS)


def aoi_bbox(crs: str = "EPSG:4326", buffer_m: float = DEFAULT_BUFFER_M,
             boundary: gpd.GeoDataFrame | None = None) -> tuple[float, float, float, float]:
    """Return (minx, miny, maxx, maxy) of the buffered preserve boundary in the given CRS."""
    if boundary is None:
        boundary = load_boundary()
    minx, miny, maxx, maxy = buffered_extent(boundary, buffer_m).to_crs(crs).total_bounds
    return float(minx), float(miny), float(maxx), float(maxy)


def aoi_wkt_wgs84(buffer_m: float = DEFAULT_BUFFER_M, boundary: gpd.GeoDataFrame | None = None) -> str:
    """Return the buffered-boundary bounding box as a WGS84 WKT polygon (for web services that take WKT)."""
    minx, miny, maxx, maxy = aoi_bbox("EPSG:4326", buffer_m, boundary)
    return (f"POLYGON(({minx:.6f} {miny:.6f},{maxx:.6f} {miny:.6f},{maxx:.6f} {maxy:.6f},"
            f"{minx:.6f} {maxy:.6f},{minx:.6f} {miny:.6f}))")
