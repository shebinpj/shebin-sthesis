"""Spatially grounded demand generation (Section 2.5).

Three generators place customers inside the land area of the Kochi Municipal Corporation:
  pop   population weighted: a WorldPop 100 m cell is drawn with probability proportional to its
        2025 population, then a residential OSM building inside that cell (or, if the cell has no
        building, a random land point inside the cell)
  bldg  building uniform: residential OSM buildings drawn with equal probability
  area  area uniform: random points on land
Each customer is snapped to the nearest node of the validated network, receives 1, 2 or 3 parcels
(probabilities 0.70, 0.20, 0.10), a service time of (3 + parcels) minutes and a delivery slot.
"""
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.transform import rowcol, xy
from shapely.geometry import Point
from shapely.ops import unary_union
from shapely.prepared import prep

from . import config as C


class DemandModel:
    def __init__(self, net):
        self.net = net
        lay = C.PROC / "kochi_layers.gpkg"
        kmc = gpd.read_file(lay, layer="kmc_boundary").to_crs(C.UTM)
        water = gpd.read_file(lay, layer="water_polygons")
        water = water[water.kind == "water"].to_crs(C.UTM)
        self.K = kmc.geometry.iloc[0]
        self.W = unary_union(water.geometry.buffer(0))
        self.LAND = self.K.difference(self.W)
        self.LANDp = prep(self.LAND)
        Kp = prep(self.K)
        self.src = rasterio.open(C.RAW_FILES["pop"])
        pop = self.src.read(1).astype(float)
        pop[(pop == self.src.nodata) | (pop < 0) | np.isnan(pop)] = 0
        r, c = np.where(pop > 0)
        xs, ys = xy(self.src.transform, r, c)
        cells = gpd.GeoDataFrame(dict(r=r, c=c, pop=pop[r, c]), geometry=gpd.points_from_xy(xs, ys),
                                 crs=self.src.crs).to_crs(C.UTM)
        self.cells = cells[[Kp.contains(g) for g in cells.geometry]].reset_index(drop=True)
        b = gpd.read_file(C.PROC / "buildings.gpkg", layer="buildings")
        b = b[b.res_eligible.astype(bool)].copy()
        b = b[[Kp.contains(Point(x, y)) for x, y in zip(b["cx"], b["cy"])]].reset_index(drop=True)
        bc = gpd.GeoSeries(gpd.points_from_xy(b["cx"], b["cy"]), crs=C.UTM).to_crs(self.src.crs)
        br, bcol = rowcol(self.src.transform, bc.x.values, bc.y.values)
        key = {(r, c): i for i, (r, c) in enumerate(zip(self.cells.r, self.cells.c))}
        b["cell"] = [key.get((r, c), -1) for r, c in zip(br, bcol)]
        self.b = b
        self.bycell = b[b.cell >= 0].groupby("cell").indices
        self.cells["n_buildings"] = [len(self.bycell.get(i, [])) for i in range(len(self.cells))]

    # ---------------------------------------------------------------- customer locations
    def _point_in_cell(self, ci, rng):
        r, c = self.cells.r[ci], self.cells.c[ci]
        x0, y0 = xy(self.src.transform, r, c, offset="ul")
        rx, ry = self.src.res
        for _ in range(50):
            x, y = x0 + rng.random() * rx, y0 - rng.random() * ry
            p = gpd.GeoSeries([Point(x, y)], crs=self.src.crs).to_crs(C.UTM).iloc[0]
            if self.LANDp.contains(p):
                return p.x, p.y
        return None

    def points(self, n, method, rng):
        pts, kind, used = [], [], set()
        b = self.b
        if method == "pop":
            w = self.cells["pop"].values / self.cells["pop"].sum()
            while len(pts) < n:
                ci = rng.choice(len(self.cells), p=w)
                idx = self.bycell.get(ci, [])
                if len(idx) > 0:
                    bi = int(rng.choice(idx))
                    if bi in used:
                        continue
                    used.add(bi)
                    pts.append((b["cx"][bi], b["cy"][bi]))
                    kind.append("building")
                else:
                    p = self._point_in_cell(ci, rng)
                    if p is None:
                        continue
                    pts.append(p)
                    kind.append("cell")
        elif method == "bldg":
            sel = rng.choice(len(b), n, replace=False)
            pts = [(b["cx"][i], b["cy"][i]) for i in sel]
            kind = ["building"] * n
        elif method == "area":
            minx, miny, maxx, maxy = self.LAND.bounds
            while len(pts) < n:
                x, y = minx + rng.random() * (maxx - minx), miny + rng.random() * (maxy - miny)
                if self.LANDp.contains(Point(x, y)):
                    pts.append((x, y))
                    kind.append("area")
        else:
            raise ValueError(method)
        return np.array(pts), kind

    # ---------------------------------------------------------------- instance
    def make_instance(self, n, method, seed, depot=None):
        rng = np.random.default_rng(seed)
        pts, kind = self.points(n, method, rng)
        snap_d, nodes = self.net.nearest(pts[:, 0], pts[:, 1])
        q = rng.choice([1, 2, 3], n, p=C.PARCEL_PROBS)
        u = rng.random(n)
        depot = self.net.depot if depot is None else depot
        return dict(n=n, method=method, seed=seed, pts=pts, src=kind, snapd=snap_d,
                    nodes=np.r_[depot, nodes], q=np.r_[0, q], u=u)


def windows(inst, scheme):
    """Delivery slot of each customer from its time-of-day preference u (depot gets the whole shift)."""
    slots = C.TW_SCHEMES[scheme]
    k = len(slots)
    idx = np.minimum((inst["u"] * k).astype(int), k - 1)
    return [(0, C.HORIZON)] + [(slots[i][0] * 3600, slots[i][1] * 3600) for i in idx]


def service(inst):
    return np.r_[0.0, (C.SERVICE_BASE_MIN + inst["q"][1:]) * 60.0]


def instance_table(inst, net):
    """One row per customer (for export to CSV/GIS)."""
    lonlat = gpd.GeoSeries(gpd.points_from_xy(inst["pts"][:, 0], inst["pts"][:, 1]), crs=C.UTM).to_crs(4326)
    return pd.DataFrame(dict(customer=np.arange(1, inst["n"] + 1), lon=lonlat.x.round(6), lat=lonlat.y.round(6),
                             origin=inst["src"], node_osmid=net.node_ids[inst["nodes"][1:]],
                             snap_m=np.round(inst["snapd"], 1), parcels=inst["q"][1:], pref_u=np.round(inst["u"], 4)))
