"""Optional: download a fresh OpenStreetMap extract from the Overpass API.

The thesis uses the frozen snapshot in data/raw (Overpass attic date 2026-10-01T11:46:00Z), and all
other scripts read those files. This script shows how such an extract is obtained and lets the
analysis be repeated for another date. It writes to data/raw_refresh/ so the frozen files are never
overwritten. Element counts of a refreshed extract can differ slightly from the frozen snapshot
(for example, the drive network query below returned 18,337 ways against 18,336 in the snapshot).

Usage: python 00_download_osm.py [YYYY-MM-DDTHH:MM:SSZ]
"""
import _path  # noqa: F401
import sys
import time
import urllib.parse
import urllib.request

from kvrp import config as C

URL = "https://overpass-api.de/api/interpreter"
DATE = sys.argv[1] if len(sys.argv) > 1 else C.OSM_DATE
B1 = "9.87,76.21,10.07,76.36"                       # network extract (south, west, north, east)
B2 = "9.85,76.19,10.09,76.38"                       # water, railway and ferry extract
BK = "9.8903,76.2369,10.0518,76.3401"               # bounding box of the corporation (buildings)
DRIVE = ('["highway"]["area"!~"yes"]["access"!~"private"]["highway"!~"abandoned|bridleway|bus_guideway|'
         'construction|corridor|cycleway|elevator|escalator|footway|no|path|pedestrian|planned|platform|'
         'proposed|raceway|razed|service|steps|track"]["motor_vehicle"!~"no"]["motorcar"!~"no"]'
         '["service"!~"alley|driveway|emergency_access|parking|parking_aisle|private"]')   # OSMnx "drive" filter
HDR = f'[timeout:600][date:"{DATE}"]'
QUERIES = {
    "kochi_drive.osm": f'[out:xml]{HDR};(way{DRIVE}({B1}););(._;>;);out;',
    "kochi_boundary_wards.json": f'[out:json]{HDR};(relation({C.KMC_RELATION});'
                                 f'relation["boundary"="local_authority"]["admin_level"="10"]({BK}););out geom;',
    "kochi_buildings.json": f'[out:json]{HDR};way["building"]({BK});out geom;',
    "kochi_water_ways.json": f'[out:json]{HDR};(way["natural"~"^(water|wetland|coastline)$"]({B2});'
                             f'way["waterway"~"^(river|canal)$"]({B2});way["landuse"="aquaculture"]({B2}););out geom;',
    "kochi_water_rel.json": f'[out:json]{HDR};relation["type"="multipolygon"]["natural"~"^(water|wetland)$"]({B2});out geom;',
    "kochi_rail_ferry.json": f'[out:json]{HDR};(way["railway"~"^(rail|subway|light_rail)$"]({B2});'
                             f'way["route"="ferry"]({B2}););out geom;',
}

if __name__ == "__main__":
    out = C.ROOT / "data" / "raw_refresh"
    out.mkdir(exist_ok=True)
    for name, q in QUERIES.items():
        for attempt in range(5):
            try:
                data = urllib.parse.urlencode({"data": q}).encode()
                with urllib.request.urlopen(urllib.request.Request(URL, data=data), timeout=900) as r:
                    (out / name).write_bytes(r.read())
                print("saved", name)
                break
            except Exception as e:  # Overpass rate limits: wait and retry
                print("retry", name, e)
                time.sleep(30 * (attempt + 1))
        time.sleep(10)
    print("Files in", out, "- copy them to data/raw with the names in src/kvrp/config.py to use them.")
