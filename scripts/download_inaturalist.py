"""Download all iNaturalist observations in the preserve area (all quality grades).

Saves one JSON record per line. Quality grade, license, and positional accuracy are kept
so filtering decisions can be made later. Observer names are not downloaded; only the
numeric user id is kept, so observer effort can be accounted for if needed.

Note: the taxon 'native'/'introduced' flags returned without a place filter are not
reliable for Georgia; don't use them to classify invasives without checking.

Run: python scripts/download_inaturalist.py
"""

import json
import time

from lullwater.download import RAW_DIR, aoi_bbox, fetch_json, record_download

URL = "https://api.inaturalist.org/v2/observations"
DEST = RAW_DIR / "inaturalist" / "inat_observations.jsonl"
FIELDS = ("id,uuid,observed_on,created_at,quality_grade,license_code,geoprivacy,obscured,"
          "positional_accuracy,location,user.id,"
          "taxon.id,taxon.name,taxon.rank,taxon.iconic_taxon_name,taxon.preferred_common_name")
PER_PAGE = 200
PAUSE_S = 1.0  # iNaturalist asks for no more than about 1 request per second


def main():
    minx, miny, maxx, maxy = aoi_bbox()
    params = {"swlat": miny, "swlng": minx, "nelat": maxy, "nelng": maxx,
              "per_page": PER_PAGE, "order_by": "id", "order": "asc", "fields": FIELDS}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    last_id, count, total = 0, 0, None
    with open(DEST, "w") as f:
        while True:
            # Page by id rather than page number: the API caps page-number paging at 10,000 results.
            page = fetch_json(URL, params={**params, "id_above": last_id})
            total = page["total_results"] if total is None else total
            results = page["results"]
            if not results:
                break
            for obs in results:
                f.write(json.dumps(obs) + "\n")
            count += len(results)
            last_id = results[-1]["id"]
            print(f"  {count:,} / {total:,} observations")
            time.sleep(PAUSE_S)
    record_download(DEST, "iNaturalist API (each record carries its own license_code)", URL,
                    notes=f"bbox swlat={miny:.6f} swlng={minx:.6f} nelat={maxy:.6f} nelng={maxx:.6f}; "
                          f"{count} observations; all quality grades.")
    print(f"Saved {DEST} ({count:,} observations)")


if __name__ == "__main__":
    main()
