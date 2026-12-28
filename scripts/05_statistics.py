"""Section 2.11: statistical analysis of the diversion, routing and computation time results.

Usage: python 05_statistics.py [results_csv]
(default results_csv = results/reference_run/all_results.csv, the run reported in the thesis)
Outputs results/stats_*.csv and results/stats_summary.json
"""
import _path  # noqa: F401
import sys
import json
import pickle
import pandas as pd

from kvrp import config as C
from kvrp import stats as S
from kvrp.routing import Network

SRC = sys.argv[1] if len(sys.argv) > 1 else C.RES / "reference_run" / "all_results.csv"

if __name__ == "__main__":
    net = Network()
    insts = pickle.load(open(C.PROC / "instances.pkl", "rb"))
    summary = {}

    # demand validation (Section 3.1)
    wv, _ = S.ward_validation(insts, net)
    summary["ward_validation_spearman"] = wv

    # network diversion (Section 3.2)
    pairs = S.diversion_pairs(net, insts)
    pairs.to_csv(C.RES / "stats_diversion_pairs.csv.gz", index=False)
    out, cats, dunn, reg = S.diversion_tests(pairs)
    cats.to_csv(C.RES / "stats_diversion_by_barrier.csv", index=False)
    dunn.to_csv(C.RES / "stats_diversion_dunn_holm.csv")
    reg.to_csv(C.RES / "stats_diversion_ols.csv")
    summary["diversion"] = out

    # routing approaches (Sections 3.3 to 3.9)
    R = pd.read_csv(SRC)
    R["method"] = R["method"].str.replace("-", " ")
    S.paired_tests(R).to_csv(C.RES / "stats_paired_nfn_vs_net_cvrptw.csv", index=False)
    S.euclid_planning(R).to_csv(C.RES / "stats_euclidean_planning.csv", index=False)

    # computation time (supervisor comment 7)
    rt_file = C.RES / "runtime_study.csv"
    if rt_file.exists():
        rt, summ, tests = S.runtime_tests(pd.read_csv(rt_file))
        rt.to_csv(C.RES / "stats_runtime_runs.csv", index=False)
        summ.to_csv(C.RES / "stats_runtime_by_size.csv", index=False)
        summary["runtime_tests"] = tests
        comp = R[R.method.isin(["NET CVRPTW", "NET CVRP", "EUC CVRPTW", "EUC CVRP", "NFN"])]
        summary["reference_run_time_to_best_s"] = comp.groupby("method").ttb_s.describe().round(3).to_dict(orient="index")

    json.dump(summary, open(C.RES / "stats_summary.json", "w"), indent=1, default=float)
    print(json.dumps(summary, indent=1, default=float)[:6000])
