"""Route geometry and map drawing (matplotlib) for the route maps and the GIS exports."""
import numpy as np
import geopandas as gpd
from shapely.geometry import LineString, box
from shapely.ops import linemerge
from scipy.sparse.csgraph import dijkstra

from . import config as C

ROUTE_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
WATER = "#dbe9f6"
EDGE = "#c9c8c2"
INK = "#262624"


class RouteDrawer:
    def __init__(self, net):
        self.net = net
        e = gpd.read_file(C.PROC / "network.gpkg", layer="edges").to_crs(C.UTM)
        e = e.sort_values("length").drop_duplicates(["u", "v"])
        self.geom = {(u, v): g for u, v, g in zip(e.u, e.v, e.geometry)}
        self.edges = e
        lay = C.PROC / "kochi_layers.gpkg"
        self.kmc = gpd.read_file(lay, layer="kmc_boundary").to_crs(C.UTM)
        w = gpd.read_file(lay, layer="water_polygons")
        self.water = w[w.kind == "water"].to_crs(C.UTM)
        self.bounds = self.kmc.buffer(900).total_bounds

    def route_lines(self, nodes, routes, cong="normal"):
        """GeoDataFrame with one LineString per route following the fastest network paths."""
        net = self.net
        nodes = np.asarray(nodes)
        rows = []
        for k, seq in enumerate(routes):
            stops = [0] + list(seq) + [0]
            src = np.unique(nodes[stops[:-1]])
            _, P = dijkstra(net.TIME[cong], directed=True, indices=src, return_predecessors=True)
            row_of = {s: i for i, s in enumerate(src)}
            parts = []
            for a, b in zip(stops[:-1], stops[1:]):
                na, nb = nodes[a], nodes[b]
                if na == nb:
                    continue
                path, cur = [nb], nb
                while cur != na:
                    cur = P[row_of[na], cur]
                    path.append(cur)
                path = path[::-1]
                for u, v in zip(path[:-1], path[1:]):
                    g = self.geom.get((net.node_ids[u], net.node_ids[v]))
                    if g is None:
                        g = LineString([(net.X[u], net.Y[u]), (net.X[v], net.Y[v])])
                    parts.append(g)
            line = linemerge(parts) if parts else None
            rows.append(dict(route=k + 1, stops=len(seq), geometry=line))
        return gpd.GeoDataFrame(rows, crs=C.UTM)

    def base(self, ax, network=True):
        bb = box(*self.bounds)
        self.water.clip(bb).plot(ax=ax, color=WATER, edgecolor="none", zorder=0)
        if network:
            self.edges.plot(ax=ax, color=EDGE, linewidth=0.15, zorder=1)
        self.kmc.boundary.plot(ax=ax, color="#52514e", linewidth=0.7, zorder=2)
        ax.set_xlim(self.bounds[0], self.bounds[2])
        ax.set_ylim(self.bounds[1], self.bounds[3])
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.set_aspect("equal")
        for s in ax.spines.values():
            s.set_edgecolor("#9a9890")
            s.set_linewidth(0.6)

    def scalebar(self, ax, km=2):
        x0, y0 = self.bounds[0] + 500, self.bounds[1] + 500
        ax.plot([x0, x0 + km * 1000], [y0, y0], color="k", lw=2, zorder=6)
        ax.text(x0 + km * 500, y0 + 250, f"{km} km", ha="center", fontsize=7, zorder=6)
        xn, yn = self.bounds[2] - 900, self.bounds[3] - 2200
        ax.annotate("N", xy=(xn, yn + 1400), xytext=(xn, yn), ha="center", fontsize=8, zorder=6,
                    arrowprops=dict(arrowstyle="-|>", color="k", lw=1.2))

    def draw_routes(self, ax, nodes, routes, cong="normal", label_routes=True, lw=1.1):
        net = self.net
        lines = self.route_lines(nodes, routes, cong)
        for k, (seq, g) in enumerate(zip(routes, lines.geometry)):
            col = ROUTE_COLORS[k % len(ROUTE_COLORS)]
            gpd.GeoSeries([g], crs=C.UTM).plot(ax=ax, color=col, linewidth=lw, zorder=3)
            idx = np.asarray(nodes)[seq]
            ax.scatter(net.X[idx], net.Y[idx], s=7, color=col, edgecolor="white", linewidth=0.3, zorder=4)
            if label_routes:
                j = idx[len(idx) // 2]
                ax.text(net.X[j], net.Y[j], str(k + 1), fontsize=6.5, color=INK, zorder=7, ha="center", va="center",
                        bbox=dict(boxstyle="circle,pad=0.15", fc="white", ec=col, lw=0.8))
        d = nodes[0]
        ax.scatter(net.X[d], net.Y[d], marker="*", s=140, color="#e34948", edgecolor="k", linewidth=0.6, zorder=8)
        ax.set_xlabel("")
        ax.set_ylabel("")
        return lines
