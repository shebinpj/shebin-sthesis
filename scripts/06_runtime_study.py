"""Computation time of the optimisation (supervisor comment 7).

For 25, 50, 100, 150 and 200 customers (population weighted demand, base windows, 40 parcel
vehicles, normal traffic, Vyttila depot) ten instances each are solved and the following times are
recorded: travel matrix computation, nearest feasible neighbour, OR-Tools construction of the first
solution (PATH_CHEAPEST_ARC), local search descent to the first local optimum (no metaheuristic), and
the guided local search run (time to best solution, time to reach 1 % and 0.1 % of the final objective). Usage: python 06_runtime_study.py [workers]
"""
import _path  # noqa: F401
import sys
import time
import pickle
import numpy as np
import pandas as pd
from multiprocessing import Pool

from kvrp import config as C
from kvrp.routing import Network, solve_ortools, nfn
from kvrp.demand import DemandModel, windows, service

SIZES = [25, 50, 100, 150, 200]
GLS_LIMIT = {25: 30, 50: 30, 100: 60, 150: 60, 200: 60}
SEED0 = 60000
OUT = C.RES / "runtime_study.csv"
HIST = C.RES / "runtime_convergence.pkl"
_net = None


def _init():
    global _net
    _net = Network()


def job(args):
    n, r, inst = args
    net = _net
    sc = C.SCENARIOS["S01"]
    q, svc, cap, tw = inst["q"], service(inst), sc["cap"], windows(inst, sc["tw"])
    t0 = time.perf_counter()
    T, L = net.fastest_matrices(inst["nodes"], sc["cong"])
    t_mat = time.perf_counter() - t0
    lam = round(L.sum() / T.sum())
    rn = nfn(L, T, q, cap, svc, tw)
    rf = solve_ortools(L, T, q, cap, svc, tw, None, span_coef=lam, first_only=True)
    rg = solve_ortools(L, T, q, cap, svc, tw, GLS_LIMIT[n], span_coef=lam)
    h = np.array(rg["hist"])
    final = rg["obj"]
    def t_within(p):
        ok = h[:, 1] <= final * (1 + p)
        return float(h[ok, 0][0])
    row = dict(n=n, rep=r, seed=inst["seed"], t_matrix_s=t_mat, t_nfn_s=rn["wall"],
               t_construct_s=rg["first_t"], obj_construct=rg["first_obj"],
               t_descent_s=rf["wall"], obj_descent=rf["obj"], gls_limit_s=GLS_LIMIT[n], t_best_s=rg["ttb"], t_1pct_s=t_within(0.01),
               t_01pct_s=t_within(0.001), obj_final=final, n_improvements=int((np.diff(np.minimum.accumulate(h[:, 1])) < 0).sum()),
               veh_nfn=len(rn["routes"]), veh_gls=len(rg["routes"]))
    return row, (n, r, rg["hist"])


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    net = Network()
    dm = DemandModel(net)
    jobs = []
    for n in SIZES:
        for r in range(C.N_REP):
            jobs.append((n, r, dm.make_instance(n, "pop", SEED0 + n * 100 + r)))
    rows, hist = [], {}
    with Pool(workers, initializer=_init) as p:
        for row, (n, r, h) in p.imap_unordered(job, jobs):
            rows.append(row)
            hist[(n, r)] = h
            print(n, r, f"matrix {row['t_matrix_s']:.1f}s descent {row['t_descent_s']:.2f}s best {row['t_best_s']:.1f}s", flush=True)
            pd.DataFrame(rows).sort_values(["n", "rep"]).to_csv(OUT, index=False)
            pickle.dump(hist, open(HIST, "wb"))
