"""Paths, constants and scenario definitions shared by all scripts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
RES = ROOT / "results"
FIG = ROOT / "figures"
GIS = ROOT / "gis"
for _p in (PROC, RES, FIG, GIS):
    _p.mkdir(parents=True, exist_ok=True)

# OpenStreetMap snapshot (Overpass API attic query, date 2026-10-01T11:46:00Z)
OSM_DATE = "2026-10-01T11:46:00Z"
RAW_FILES = dict(
    boundary=RAW / "kochi_boundary_wards_20261001.json",
    drive=RAW / "kochi_drive_20261001.osm",
    buildings=RAW / "kochi_buildings_20261001.json",
    water_ways=RAW / "kochi_water_ways_20261001.json",
    water_rel=RAW / "kochi_water_rel_20261001.json",
    rail_ferry=RAW / "kochi_rail_ferry_20261001.json",
    pop=RAW / "pop_kochi.tif",
)
# WorldPop Global2 R2025A constrained population 2025, 100 m, India (doi:10.5258/SOTON/WP00839),
# cropped to this window (lon_min, lat_min, lon_max, lat_max)
POP_CROP = (76.19, 9.85, 76.38, 10.09)
BBOX = dict(south=9.87, west=76.21, north=10.07, east=76.36)

KMC_RELATION = 11322588          # Kochi Municipal Corporation boundary relation
UTM = 32643                      # WGS 84 / UTM zone 43N
BUFFER_M = 2000                  # network clipping buffer around the corporation

DEPOT_OSMID = 9351807615         # Vyttila, NH 66 corridor (9.9670 N, 76.3181 E)
HORIZON = 10 * 3600              # 09.00 to 19.00, seconds after 09.00

# free-flow speeds (km/h) and congestion factors by road class
SPEED = {"trunk": 40, "primary": 32, "secondary": 28, "tertiary": 24,
         "unclassified": 20, "residential": 18, "living_street": 12}
CONG = {
    "normal": {k: 1.0 for k in SPEED},
    "moderate": {"trunk": 0.70, "primary": 0.70, "secondary": 0.75, "tertiary": 0.80,
                 "unclassified": 0.90, "residential": 0.90, "living_street": 0.95},
    "heavy": {"trunk": 0.45, "primary": 0.50, "secondary": 0.55, "tertiary": 0.65,
              "unclassified": 0.80, "residential": 0.80, "living_street": 0.90},
}

# demand parameters (Section 2.5)
PARCEL_PROBS = [0.70, 0.20, 0.10]          # 1, 2, 3 parcels per stop
SERVICE_BASE_MIN = 3                        # service time = (3 + parcels) minutes
TW_SCHEMES = {"wide": [(0, 4.5), (4.5, 9)],
              "base": [(0, 3), (3, 6), (6, 9)],
              "narrow": [(0, 2), (2, 4), (4, 6), (6, 8)]}   # hours after 09.00
INSTANCE_SETS = {("pop", 100): 1000, ("pop", 50): 2000, ("pop", 150): 3000,
                 ("bldg", 100): 4000, ("area", 100): 5000}  # base seed, +replication
N_REP = 10
RESIDENTIAL_TAGS = {"yes", "house", "detached", "apartments", "semidetached_house", "residential",
                    "terrace", "bungalow", "hut", "dormitory", "flats", "villa", "cabin"}
MIN_BUILDING_M2 = 20

# routing scenarios (Section 2.9)
SCENARIOS = {
    "S01": dict(label="Base case", inst=("pop", 100), cap=40, cong="normal", tw="base"),
    "S02": dict(label="Low demand", inst=("pop", 50), cap=40, cong="normal", tw="base"),
    "S03": dict(label="High demand", inst=("pop", 150), cap=40, cong="normal", tw="base"),
    "S04": dict(label="Building uniform", inst=("bldg", 100), cap=40, cong="normal", tw="base"),
    "S05": dict(label="Area uniform", inst=("area", 100), cap=40, cong="normal", tw="base"),
    "S06": dict(label="Moderate congestion", inst=("pop", 100), cap=40, cong="moderate", tw="base"),
    "S07": dict(label="Heavy congestion", inst=("pop", 100), cap=40, cong="heavy", tw="base"),
    "S08": dict(label="Two wheeler", inst=("pop", 100), cap=20, cong="normal", tw="base"),
    "S09": dict(label="Small van", inst=("pop", 100), cap=80, cong="normal", tw="base"),
    "S10": dict(label="Wide windows", inst=("pop", 100), cap=40, cong="normal", tw="wide"),
    "S11": dict(label="Narrow windows", inst=("pop", 100), cap=40, cong="normal", tw="narrow"),
}
TIME_LIMIT = {50: 10, 100: 20, 150: 30}    # OR-Tools search time (s) by number of customers
FIXED_VEHICLE_COST = 100000
