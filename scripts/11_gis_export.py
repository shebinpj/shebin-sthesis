"""GIS exports (supervisor comment 3): GeoPackage, GeoJSON (EPSG:4326) and KML of the study area,
network, demand, depots and optimised routes. The QGIS project gis/Kochi_VRP.qgz is built from the
GeoPackage by 12_qgis_project.py."""
import _path  # noqa: F401
import json
import pickle
import shutil
import numpy as np
import pandas as pd
import geopandas as gpd
import simplekml
from shapely.geometry import Point

from kvrp import config as C
from kvrp.routing import Network
from kvrp.demand import windows, service
from kvrp.maps import RouteDrawer, ROUTE_COLORS

GPKG = C.GIS / "kochi_vrp_layers.gpkg"
GJ = C.GIS / "geojson"
GJ.mkdir(exist_ok=True)
DEPOTS = {"Vyttila": 9351807615, "Edappally": 2178630148, "Kaloor": 1399834230, "Thoppumpady": 1537753087}


def hhmm(sec):
    sec = int(round(sec))
    return f"{9 + sec // 3600:02d}:{(sec % 3600) // 60:02d}"


def stops_table(net, nodes, routes, inst, scheme, label, method):
    tw = windows(inst, scheme)
    rows = []
    for k, seq in enumerate(routes):
        for pos, c in enumerate(seq):
            nd = nodes[c]
            rows.append(dict(scenario=label, method=method, route=k + 1, seq=pos + 1, customer=int(c),
                             parcels=int(inst["q"][c]), slot_start=hhmm(tw[c][0]), slot_end=hhmm(tw[c][1]),
                             service_min=float(service(inst)[c] / 60), node_osmid=int(net.node_ids[nd]),
                             geometry=Point(net.X[nd], net.Y[nd])))
    return gpd.GeoDataFrame(rows, crs=C.UTM)


def umap_export(out):
    """Small GeoJSON files with uMap styling (simplified lines) for a public web map."""
    import json as _json
    um = C.GIS / "umap"
    um.mkdir(exist_ok=True)
    r = out["routes"].copy()
    r = r[(r.scenario == "S01 Base case") | r.scenario.str.contains("depot")].copy()
    r["geometry"] = r.to_crs(C.UTM).geometry.simplify(5).to_crs(4326)
    feats = []
    for row in r.itertuples():
        col = ROUTE_COLORS[(row.route - 1) % len(ROUTE_COLORS)]
        feats.append(dict(type="Feature", geometry=_json.loads(gpd.GeoSeries([row.geometry]).to_json())["features"][0]["geometry"],
                          properties=dict(name=f"{row.scenario} | {row.method} | route {row.route}",
                                          description=f"{row.stops} stops, {row.length_km:.1f} km",
                                          _umap_options=dict(color=col, weight=3, opacity=0.9))))
    _json.dump(dict(type="FeatureCollection", features=feats), open(um / "umap_routes.geojson", "w"))
    d = out["depots"]
    _json.dump(_json.loads(d.assign(name=d.depot).to_json()), open(um / "umap_depots.geojson", "w"))
    k = out["kmc_boundary"].copy()
    k["geometry"] = k.to_crs(C.UTM).geometry.simplify(10).to_crs(4326)
    k["name"] = "Kochi Municipal Corporation"
    _json.dump(_json.loads(k[["name", "geometry"]].to_json()), open(um / "umap_kmc_boundary.geojson", "w"))
    c = out["customers_base_rep1"]
    _json.dump(_json.loads(c[["customer", "parcels", "geometry"]].assign(name=c.customer.astype(str)).to_json()),
               open(um / "umap_customers_base_rep1.geojson", "w"))


def main():
    net = Network()
    rd = RouteDrawer(net)
    insts = pickle.load(open(C.PROC / "instances.pkl", "rb"))
    lay = C.PROC / "kochi_layers.gpkg"
    out = {}
    out["kmc_boundary"] = gpd.read_file(lay, layer="kmc_boundary")
    out["wards"] = gpd.read_file(lay, layer="wards")
    w = gpd.read_file(lay, layer="water_polygons")
    out["water_bodies"] = w[(w.kind == "water")]
    rf = gpd.read_file(lay, layer="rail_ferry")
    k = out["kmc_boundary"].to_crs(C.UTM).buffer(3000).to_crs(4326).iloc[0]
    out["railway_ferry"] = rf[rf.intersects(k)]
    e = gpd.read_file(C.PROC / "network.gpkg", layer="edges")
    out["road_network"] = e[["u", "v", "name", "road_class", "oneway", "length", "speed_kph", "travel_time", "bridge", "geometry"]]
    dep = [dict(depot=n, osmid=o, base=(n == "Vyttila"), geometry=Point(net.lon[net.index_of(o)], net.lat[net.index_of(o)]))
           for n, o in DEPOTS.items()]
    out["depots"] = gpd.GeoDataFrame(dep, crs=4326)
    cells = pd.read_csv(C.PROC / "population_cells.csv")
    import rasterio
    from rasterio.transform import xy
    src = rasterio.open(C.RAW_FILES["pop"])
    xs, ys = xy(src.transform, cells.r.values, cells.c.values)
    out["population_cells_2025"] = gpd.GeoDataFrame(cells[["pop", "n_buildings"]], geometry=gpd.points_from_xy(xs, ys), crs=4326)
    # customers of the base instance (replication 1)
    I = insts[("pop", 100, 0)]
    cust = pd.read_csv(C.PROC / "customers_all_instances.csv")
    cust = cust[cust.instance == "pop100_r00"]
    out["customers_base_rep1"] = gpd.GeoDataFrame(cust, geometry=gpd.points_from_xy(cust.lon, cust.lat), crs=4326)

    route_layers, stop_layers = [], []
    sr = pickle.load(open(C.RES / "scenario_routes_rep1.pkl", "rb"))
    for sid, s in sr.items():
        sc = C.SCENARIOS[sid]
        inst = insts[sc["inst"] + (0,)]
        for m, routes in s["routes"].items():
            g = rd.route_lines(s["nodes"], routes, sc["cong"])
            g["scenario"] = f"{sid} {sc['label']}"
            g["method"] = m
            g["depot"] = "Vyttila"
            route_layers.append(g)
            stop_layers.append(stops_table(net, s["nodes"], routes, inst, sc["tw"], f"{sid} {sc['label']}", m))
    dr = pickle.load(open(C.RES / "depot_routes.pkl", "rb"))
    for name in DEPOTS:
        s = dr[(name, 0)]
        g = rd.route_lines(s["nodes"], s["routes"]["NET CVRPTW"])
        g["scenario"] = f"S01 Base case, depot {name}"
        g["method"] = "NET CVRPTW"
        g["depot"] = name
        route_layers.append(g)
    routes = pd.concat(route_layers, ignore_index=True).to_crs(4326)
    routes["length_km"] = gpd.GeoSeries(routes.geometry, crs=4326).to_crs(C.UTM).length / 1000
    out["routes"] = routes
    out["route_stops"] = pd.concat(stop_layers, ignore_index=True).to_crs(4326)

    if GPKG.exists():
        GPKG.unlink()
    for name, g in out.items():
        g = g.to_crs(4326)
        g.to_file(GPKG, layer=name)
        g.to_file(GJ / f"{name}.geojson", driver="GeoJSON")
    shutil.copy(C.RAW_FILES["pop"], C.GIS / "worldpop_2025_kochi_100m.tif")

    # KML for Google Earth / Google My Maps / uMap
    kml = simplekml.Kml(name="Kochi last-mile routing (OSM 1 Oct 2026)")
    fb = kml.newfolder(name="Study area")
    for geom in out["kmc_boundary"].geometry:
        polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
        for p in polys:
            pol = fb.newpolygon(name="Kochi Municipal Corporation", outerboundaryis=list(p.exterior.coords))
            pol.style.polystyle.fill = 0
            pol.style.linestyle.width = 2
    fd = kml.newfolder(name="Depots")
    for r in out["depots"].itertuples():
        pt = fd.newpoint(name=r.depot, coords=[(r.geometry.x, r.geometry.y)])
        pt.style.iconstyle.icon.href = "http://maps.google.com/mapfiles/kml/paddle/red-stars.png"
    for scen, g in out["routes"].groupby("scenario", sort=False):
        f = kml.newfolder(name=scen)
        for r in g.itertuples():
            geoms = r.geometry.geoms if r.geometry.geom_type == "MultiLineString" else [r.geometry]
            for ln in geoms:
                ls = f.newlinestring(name=f"{r.method} route {r.route}", coords=list(ln.coords),
                                     description=f"{r.stops} stops, {r.length_km:.1f} km")
                hexc = ROUTE_COLORS[(r.route - 1) % len(ROUTE_COLORS)].lstrip("#")
                ls.style.linestyle.color = simplekml.Color.rgb(int(hexc[0:2], 16), int(hexc[2:4], 16), int(hexc[4:6], 16))
                ls.style.linestyle.width = 3
    fc = kml.newfolder(name="Customers base instance rep 1")
    for r in out["customers_base_rep1"].itertuples():
        fc.newpoint(name=str(r.customer), coords=[(r.lon, r.lat)], description=f"{r.parcels} parcels")
    kml.save(C.GIS / "kochi_vrp_routes.kml")
    umap_export(out)
    print({k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    main()
