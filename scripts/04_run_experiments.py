"""Section 2.9: all 11 scenarios x 10 replications with every routing approach.

Full run takes about 75 minutes on two cores. OR-Tools stops on a time limit, so its routes can
differ slightly between machines and runs; the nearest feasible neighbour results are deterministic.
The run used in the thesis is stored in results/reference_run/all_results.csv.
Usage: python 04_run_experiments.py [S01,S02,...] [workers]
"""
import _path  # noqa: F401
import sys
import pickle
import pandas as pd
from multiprocessing import Pool

from kvrp import config as C
from kvrp.routing import Network
from kvrp.experiments import run_case

_net = _insts = None


def _init():
    global _net, _insts
    _net = Network()
    _insts = pickle.load(open(C.PROC / "instances.pkl", "rb"))


def job(args):
    sid, rep = args
    sc = C.SCENARIOS[sid]
    rows, routes = run_case(_net, _insts[sc["inst"] + (rep,)], sc)
    for r in rows:
        r.update(sid=sid, rep=rep)
    return rows, (sid, rep, routes)


if __name__ == "__main__":
    sids = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] != "all" else list(C.SCENARIOS)
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    jobs = [(s, r) for s in sids for r in range(C.N_REP)]
    out, allr = [], {}
    tag = "all" if len(sids) == len(C.SCENARIOS) else "_".join(sids)
    with Pool(workers, initializer=_init) as p:
        for rows, (sid, rep, ro) in p.imap_unordered(job, jobs):
            out.extend(rows)
            allr[(sid, rep)] = ro
            print(sid, rep, flush=True)
            pd.DataFrame(out).to_csv(C.RES / f"results_{tag}.csv", index=False)
            pickle.dump(allr, open(C.RES / f"routes_{tag}.pkl", "wb"))
