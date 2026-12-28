"""Road network construction (Section 2.4) with OSMnx 2.1.1 and NetworkX 3.6.1.

Steps: read the Overpass XML, simplify topology, clip to the corporation plus a 2 km buffer,
keep the largest strongly connected component, assign class speeds and save the graph as
GraphML and GeoPackage together with compact arrays used for the shortest path computations.
"""
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import networkx as nx
import osmnx as ox

from . import config as C

ox.settings.log_console = False


def _first(v):
    return v[0] if isinstance(v, list) else v


def road_class(h):
    h = str(_first(h)).replace("_link", "")
    return "unclassified" if h == "road" else h


def build(verbose=True):
    G = ox.graph_from_xml(C.RAW_FILES["drive"], simplify=True, retain_all=True)
    kmc = gpd.read_file(C.PROC / "kochi_layers.gpkg", layer="kmc_boundary")
    buf = kmc.to_crs(C.UTM).buffer(C.BUFFER_M).to_crs(4326).iloc[0]
    Gb = ox.truncate.truncate_graph_polygon(G, buf, truncate_by_edge=True)
    scc = max(nx.strongly_connected_components(Gb), key=len)
    Gs = Gb.subgraph(scc).copy()
    nx.set_node_attributes(Gs, ox.stats.count_streets_per_node(Gs), "street_count")
    for u, v, k, d in Gs.edges(keys=True, data=True):
        d["road_class"] = road_class(d["highway"])
        d["speed_kph"] = float(C.SPEED[d["road_class"]])
        d["travel_time"] = d["length"] / (d["speed_kph"] / 3.6)
    stats = dict(raw_nodes=len(G), raw_edges=G.number_of_edges(), buffer_nodes=len(Gb),
                 buffer_edges=Gb.number_of_edges(), nodes=len(Gs), edges=Gs.number_of_edges(),
                 removed_nodes=len(Gb) - len(Gs),
                 n_scc=nx.number_strongly_connected_components(Gb))
    ox.save_graphml(Gs, C.PROC / "kochi_drive_lscc.graphml")
    nodes, edges = ox.graph_to_gdfs(Gs)
    edges = edges.reset_index()
    keep = ["u", "v", "key", "osmid", "name", "highway", "road_class", "oneway", "length", "speed_kph",
            "travel_time", "bridge", "maxspeed", "lanes", "geometry"]
    e2 = edges[[c for c in keep if c in edges.columns]].copy()
    for c in ["osmid", "name", "highway", "bridge", "maxspeed", "lanes"]:
        if c in e2:
            e2[c] = e2[c].apply(lambda v: ";".join(map(str, v)) if isinstance(v, list) else (None if pd.isna(v) else str(v)))
    e2["oneway"] = e2["oneway"].astype(bool)
    e2.to_file(C.PROC / "network.gpkg", layer="edges")
    nodes[["x", "y", "street_count", "geometry"]].reset_index().to_file(C.PROC / "network.gpkg", layer="nodes")
    _save_arrays(nodes, edges)
    stats.update(_validation_stats(Gs, nodes, edges))
    json.dump(stats, open(C.RES / "network_stats.json", "w"), indent=1, default=float)
    if verbose:
        print(json.dumps(stats, indent=1, default=float))
    return Gs


def _save_arrays(nodes, edges):
    node_ids = np.array(nodes.index)
    idx = {n: i for i, n in enumerate(node_ids)}
    nu = nodes.to_crs(C.UTM)
    u = edges["u"].map(idx).values
    v = edges["v"].map(idx).values
    L = edges["length"].values
    rc = edges["road_class"].values
    out = {}
    g = pd.DataFrame(dict(u=u, v=v, L=L)).groupby(["u", "v"])["L"].min().reset_index()
    out.update(len_u=g.u.values, len_v=g.v.values, len_w=g.L.values)
    for sc, fac in C.CONG.items():
        sp = np.array([C.SPEED[h] * fac[h] for h in rc])
        T = L / (sp / 3.6)
        d = pd.DataFrame(dict(u=u, v=v, T=T, L=L)).sort_values("T").groupby(["u", "v"]).first().reset_index()
        out.update({f"{sc}_u": d.u.values, f"{sc}_v": d.v.values, f"{sc}_t": d["T"].values, f"{sc}_l": d["L"].values})
    np.savez(C.PROC / "net_arrays.npz", node_ids=node_ids, X=nu.geometry.x.values, Y=nu.geometry.y.values,
             lon=nodes.x.values, lat=nodes.y.values, N=len(node_ids), **out)


def _validation_stats(Gs, nodes, edges):
    st = {}
    und = ox.convert.to_undirected(Gs)
    ue = ox.graph_to_gdfs(und, nodes=False).reset_index()
    ue["road_class"] = ue["highway"].apply(road_class)
    st["undirected_km"] = float(ue["length"].sum() / 1000)
    st["directed_km"] = float(edges["length"].sum() / 1000)
    st["dead_ends"] = int((nodes.street_count == 1).sum())
    st["intersections"] = int((nodes.street_count >= 3).sum())
    st["mean_streets_per_node"] = float(nodes.street_count.mean())
    st["km_by_class_undirected"] = (ue.groupby("road_class")["length"].sum() / 1000).round(2).to_dict()
    st["oneway_share_len"] = float((edges.oneway.astype(bool) * edges["length"]).sum() / edges["length"].sum())
    st["maxspeed_cov_len"] = float((edges["maxspeed"].notna() * edges["length"]).sum() / edges["length"].sum()) if "maxspeed" in edges else 0.0
    st["lanes_cov_len"] = float((edges["lanes"].notna() * edges["length"]).sum() / edges["length"].sum()) if "lanes" in edges else 0.0
    st["bridge_edges_undirected"] = int(ue["bridge"].notna().sum()) if "bridge" in ue else 0
    st["mean_edge_len_m"] = float(ue["length"].mean())
    st["median_edge_len_m"] = float(ue["length"].median())
    return st
