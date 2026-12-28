"""Convert the Overpass JSON snapshots into GeoPackage layers (boundary, wards, water, rail, buildings)."""
import json
import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union, polygonize
from shapely.validation import make_valid

from . import config as C


def relation_to_polygon(rel):
    """Assemble an OSM multipolygon relation (outer and inner member ways) into a shapely geometry."""
    outers, inners = [], []
    for m in rel.get("members", []):
        if m["type"] != "way" or "geometry" not in m:
            continue
        pts = [(p["lon"], p["lat"]) for p in m["geometry"] if p]
        if len(pts) < 2:
            continue
        (inners if m.get("role") == "inner" else outers).append(LineString(pts))
    if not outers:
        return None
    poly = unary_union(list(polygonize(unary_union(outers))))
    if inners:
        poly = poly.difference(unary_union(list(polygonize(unary_union(inners)))))
    return make_valid(poly)


def boundary_and_wards():
    d = json.load(open(C.RAW_FILES["boundary"], encoding="utf-8"))
    rows = []
    for e in d["elements"]:
        if e["type"] != "relation":
            continue
        t = e["tags"]
        rows.append(dict(osm_id=e["id"], name=t.get("name", ""), admin_level=t.get("admin_level"),
                         ref=t.get("ref", ""), geometry=relation_to_polygon(e)))
    g = gpd.GeoDataFrame(rows, crs=4326)
    kmc = g[g.osm_id == C.KMC_RELATION].copy()
    wards = g[g.admin_level == "10"].copy()
    # keep only wards whose interior lies in the corporation (drops panchayat wards on the edge)
    k = kmc.geometry.iloc[0]
    inside = wards.to_crs(C.UTM).intersection(kmc.to_crs(C.UTM).geometry.iloc[0]).area / wards.to_crs(C.UTM).area
    wards = wards[inside.values > 0.5].copy()
    kmc["area_km2"] = kmc.to_crs(C.UTM).area / 1e6
    wards["area_km2"] = wards.to_crs(C.UTM).area / 1e6
    return kmc, wards


def water_layers():
    polys, lines = [], []
    for e in json.load(open(C.RAW_FILES["water_ways"], encoding="utf-8"))["elements"]:
        t = e.get("tags", {})
        if e["type"] != "way":
            continue
        pts = [(p["lon"], p["lat"]) for p in e["geometry"]]
        if t.get("natural") == "coastline" or (t.get("waterway") in ("river", "canal") and t.get("natural") != "water"):
            lines.append(dict(kind=t.get("natural") or t.get("waterway"), name=t.get("name", ""), geometry=LineString(pts)))
        elif len(pts) >= 4 and pts[0] == pts[-1]:
            polys.append(dict(osm_id=e["id"], kind=t.get("natural", "water"), water=t.get("water", ""),
                              landuse=t.get("landuse", ""), name=t.get("name", ""), geometry=Polygon(pts)))
    for e in json.load(open(C.RAW_FILES["water_rel"], encoding="utf-8"))["elements"]:
        if e["type"] != "relation":
            continue
        t = e["tags"]
        p = relation_to_polygon(e)
        if p is None or p.is_empty:
            continue
        polys.append(dict(osm_id=e["id"], kind=t.get("natural", "water"), water=t.get("water", ""),
                          landuse=t.get("landuse", ""), name=t.get("name", ""), geometry=p))
    wp = gpd.GeoDataFrame(polys, crs=4326)
    bb = box(C.POP_CROP[0], C.POP_CROP[1], C.POP_CROP[2], C.POP_CROP[3])
    wp["geometry"] = wp.geometry.apply(lambda g: make_valid(g.buffer(0)).intersection(bb))
    wp = wp[~wp.geometry.is_empty].copy()
    wp["area_ha"] = wp.to_crs(C.UTM).area / 1e4
    wl = gpd.GeoDataFrame(lines, crs=4326)
    return wp, wl


def rail_ferry():
    rows = []
    for e in json.load(open(C.RAW_FILES["rail_ferry"], encoding="utf-8"))["elements"]:
        if e["type"] != "way":
            continue
        t = e.get("tags", {})
        rows.append(dict(osm_id=e["id"], rail=t.get("railway", ""), route=t.get("route", ""), name=t.get("name", ""),
                         service=t.get("service", ""), bridge=t.get("bridge", ""),
                         geometry=LineString([(p["lon"], p["lat"]) for p in e["geometry"]])))
    rf = gpd.GeoDataFrame(rows, crs=4326)
    rf["len_km"] = rf.to_crs(C.UTM).length / 1000
    return rf


def buildings(kmc):
    rows = []
    for e in json.load(open(C.RAW_FILES["buildings"], encoding="utf-8"))["elements"]:
        if e["type"] != "way" or "geometry" not in e:
            continue
        pts = [(p["lon"], p["lat"]) for p in e["geometry"]]
        if len(pts) < 4:
            continue
        rows.append(dict(osm_id=e["id"], building=e["tags"].get("building", "yes"), geometry=Polygon(pts)))
    b = gpd.GeoDataFrame(rows, crs=4326)
    b["geometry"] = b.buffer(0)
    bu = b.to_crs(C.UTM)
    b["area_m2"] = bu.area
    b["cx"] = bu.centroid.x
    b["cy"] = bu.centroid.y
    k = kmc.to_crs(C.UTM).geometry.iloc[0]
    b["in_kmc"] = gpd.GeoSeries(gpd.points_from_xy(b["cx"], b["cy"]), crs=C.UTM).within(k).values
    b["res_eligible"] = b.building.isin(C.RESIDENTIAL_TAGS) & (b.area_m2 >= C.MIN_BUILDING_M2)
    return b


def build_all(verbose=True):
    kmc, wards = boundary_and_wards()
    wp, wl = water_layers()
    rf = rail_ferry()
    b = buildings(kmc)
    out = C.PROC / "kochi_layers.gpkg"
    if out.exists():
        out.unlink()
    kmc.to_file(out, layer="kmc_boundary")
    wards.to_file(out, layer="wards")
    wp.to_file(out, layer="water_polygons")
    wl.to_file(out, layer="water_lines")
    rf.to_file(out, layer="rail_ferry")
    b.to_file(C.PROC / "buildings.gpkg", layer="buildings")
    if verbose:
        k = kmc.to_crs(C.UTM).geometry.iloc[0]
        W = unary_union(wp[wp.kind == "water"].to_crs(C.UTM).geometry)
        print(f"KMC area {kmc.area_km2.iloc[0]:.2f} km2, water inside {k.intersection(W).area/1e6:.2f} km2, "
              f"land {k.difference(W).area/1e6:.2f} km2")
        print(f"wards {len(wards)} covering {wards.area_km2.sum():.2f} km2")
        print(f"buildings in file {len(b)}, centroid inside KMC {int(b.in_kmc.sum())}, "
              f"residential eligible inside KMC {int((b.in_kmc & b.res_eligible).sum())}")
    return kmc, wards, wp, wl, rf, b
