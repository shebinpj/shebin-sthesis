"""Alternative depot locations (supervisor comment 8).

The ten base instances (100 customers, population weighted, three 3 h windows, 40 parcel vehicles,
normal traffic) are solved from four depot sites with the same customers. Usage:
python 07_depot_study.py [workers]
"""
import _path  # noqa: F401
import sys
import pickle
import pandas as pd
from multiprocessing import Pool

from kvrp import config as C
from kvrp.routing import Network
from kvrp.experiments import run_case

DEPOTS = {  # name: (OSM node id, description)
    "Vyttila": (9351807615, "NH 66 south of Vyttila junction (base depot)"),
    "Edappally": (2178630148, "NH 66 at Edappally junction, north mainland"),
    "Kaloor": (1399834230, "Kaloor, central mainland"),
    "Thoppumpady": (1537753087, "Thoppumpady, West Kochi across the backwater"),
}
_net = _insts = None


def _init():
    global _net, _insts
    _net = Network()
    _insts = pickle.load(open(C.PROC / "instances.pkl", "rb"))


def job(args):
    name, rep = args
    sc = C.SCENARIOS["S01"]
    inst = _insts[sc["inst"] + (rep,)]
    rows, routes = run_case(_net, inst, sc, methods=["NET CVRPTW", "NFN", "EUC CVRPTW"],
                            depot=_net.index_of(DEPOTS[name][0]))
    for r in rows:
        r.update(depot=name, rep=rep)
    return rows, (name, rep, routes)


def summarise():
    """Depot to customer distances and tests of the depot effect (Friedman, Wilcoxon against Vyttila, Holm)."""
    import json
    import numpy as np
    from scipy import stats
    net = Network()
    insts = pickle.load(open(C.PROC / "instances.pkl", "rb"))
    rows = []
    for name, (osm, _) in DEPOTS.items():
        d = net.index_of(osm)
        for r in range(C.N_REP):
            nodes = insts[("pop", 100, r)]["nodes"].copy()
            nodes[0] = d
            T, L = net.fastest_matrices(nodes, "normal")
            rows.append(dict(depot=name, rep=r, net_km=L[0, 1:].mean() / 1000, time_min=T[0, 1:].mean() / 60,
                             back_km=L[1:, 0].mean() / 1000))
    acc = pd.DataFrame(rows)
    acc.to_csv(C.RES / "depot_access.csv", index=False)
    d = pd.read_csv(C.RES / "depot_study.csv")
    out = {}
    for m in ["NET CVRPTW", "NFN", "EUC CVRPTW"]:
        for c in ["dist_km", "dur_h"]:
            w = d[d.method == m].pivot(index="rep", columns="depot", values=c)[list(DEPOTS)]
            fr = stats.friedmanchisquare(*[w[k] for k in DEPOTS])
            pv = {k: stats.wilcoxon(w[k], w["Vyttila"]).pvalue for k in DEPOTS if k != "Vyttila"}
            order = sorted(pv, key=pv.get)
            holm, run = {}, 0.0
            for i, k in enumerate(order):
                run = max(run, min(1.0, pv[k] * (len(order) - i)))
                holm[k] = run
            out[f"{m}|{c}"] = dict(friedman_chi2=fr.statistic, friedman_p=fr.pvalue,
                                   mean={k: w[k].mean() for k in DEPOTS},
                                   pct_vs_vyttila={k: (w[k].mean() / w["Vyttila"].mean() - 1) * 100 for k in DEPOTS},
                                   wilcoxon_vs_vyttila_holm=holm)
    for k in DEPOTS:
        a = d[(d.depot == k) & (d.method == "NFN")].set_index("rep").dist_km
        b = d[(d.depot == k) & (d.method == "NET CVRPTW")].set_index("rep").dist_km
        out[f"saving_vs_nfn_pct|{k}"] = float(((a - b) / a * 100).mean())
    json.dump(out, open(C.RES / "depot_tests.json", "w"), indent=1, default=float)
    print(acc.groupby("depot")[["net_km", "time_min"]].mean().round(2))
    print(json.dumps(out, indent=1, default=float)[:3000])


if __name__ == "__main__":
    if "--summary" in sys.argv:
        summarise()
        sys.exit()
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    jobs = [(d, r) for d in DEPOTS for r in range(C.N_REP)]
    out, allr = [], {}
    with Pool(workers, initializer=_init) as p:
        for rows, (d, r, ro) in p.imap_unordered(job, jobs):
            out.extend(rows)
            allr[(d, r)] = ro
            print(d, r, flush=True)
            pd.DataFrame(out).to_csv(C.RES / "depot_study.csv", index=False)
            pickle.dump(allr, open(C.RES / "depot_routes.pkl", "wb"))
