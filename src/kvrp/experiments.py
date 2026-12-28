"""Experiment runner (Section 2.9): solves one instance under one scenario with every routing approach."""
import numpy as np

from . import config as C
from .demand import windows, service
from .routing import solve_ortools, nfn, simulate, best_departure, summarize

METHODS_TW = ["NET CVRPTW", "NFN", "EUC CVRPTW"]
METHODS_NOTW = ["NET CVRP", "EUC CVRP"]


def run_case(net, inst, sc, time_limit=None, methods=None, depot=None):
    """Return (rows, routes). Routes are lists of matrix indices; index 0 is the depot."""
    nodes = inst["nodes"].copy()
    if depot is not None:
        nodes[0] = depot
    q, svc, cap = inst["q"], service(inst), sc["cap"]
    tw = windows(inst, sc["tw"])
    tl = time_limit or C.TIME_LIMIT.get(inst["n"], 20)
    if methods is None:
        methods = METHODS_TW + ([] if sc["tw"] != "base" else METHODS_NOTW)
    T, L = net.fastest_matrices(nodes, sc["cong"])
    E = net.euclid_matrix(nodes)
    vbar = L.sum() / T.sum()           # mean network speed (m/s) used to convert Euclidean metres into seconds
    Te = E / vbar
    lam = round(vbar)                  # span cost coefficient
    rows, routes = [], {}

    def record(method, res, sims, **extra):
        d = dict(method=method, **summarize(sims, cap), comp_s=res.get("wall", 0.0),
                 ttb_s=res.get("ttb", res.get("wall", 0.0)), vbar=vbar, **extra)
        rows.append(d)
        routes[method] = res["routes"]

    for m in methods:
        if m == "NET CVRPTW":
            r = solve_ortools(L, T, q, cap, svc, tw, tl, span_coef=lam)
            sims = [simulate(s, T, L, svc, tw, q, best_departure(s, T, svc, tw)) for s in r["routes"]]
            record(m, r, sims, obj=r["obj"])
        elif m == "NFN":
            r = nfn(L, T, q, cap, svc, tw)
            sims = [simulate(s, T, L, svc, tw, q, best_departure(s, T, svc, tw)) for s in r["routes"]]
            record(m, r, sims)
        elif m == "EUC CVRPTW":
            r = solve_ortools(E, Te, q, cap, svc, tw, tl, span_coef=lam)
            plan_km = sum(E[[0] + s, s + [0]].sum() for s in r["routes"]) / 1000
            sims = [simulate(s, T, L, svc, tw, q, best_departure(s, Te, svc, tw)) for s in r["routes"]]
            record(m, r, sims, plan_km=plan_km)
        elif m == "NET CVRP":
            r = solve_ortools(L, T, q, cap, svc, None, tl, span_coef=lam)
            sims = [simulate(s, T, L, svc, tw, q, 0.0, wait_allowed=False) for s in r["routes"]]
            record(m, r, sims, obj=r["obj"])
        elif m == "EUC CVRP":
            r = solve_ortools(E, Te, q, cap, svc, None, tl, span_coef=lam)
            plan_km = sum(E[[0] + s, s + [0]].sum() for s in r["routes"]) / 1000
            sims = [simulate(s, T, L, svc, tw, q, 0.0, wait_allowed=False) for s in r["routes"]]
            record(m, r, sims, plan_km=plan_km)
    return rows, dict(nodes=nodes, routes=routes)
