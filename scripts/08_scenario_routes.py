"""Optimised routes of replication 1 for selected scenarios, used for the route maps (comment 8).

The base case (S01) is taken from the depot study (Vyttila depot, replication 1) when that file exists,
so that the base case maps of Figures 3.15 and 3.16 show the same plan."""
import _path  # noqa: F401
import pickle
import pandas as pd
from kvrp import config as C
from kvrp.routing import Network
from kvrp.experiments import run_case

MAP_SCENARIOS = ["S01", "S03", "S07", "S08", "S09", "S11"]

if __name__ == "__main__":
    net = Network()
    insts = pickle.load(open(C.PROC / "instances.pkl", "rb"))
    out, allr = [], {}
    dep_file = C.RES / "depot_routes.pkl"
    for sid in MAP_SCENARIOS:
        sc = C.SCENARIOS[sid]
        if sid == "S01" and dep_file.exists():
            dr = pickle.load(open(dep_file, "rb"))[("Vyttila", 0)]
            dd = pd.read_csv(C.RES / "depot_study.csv")
            dd = dd[(dd.depot == "Vyttila") & (dd.rep == 0) & dd.method.isin(["NET CVRPTW", "NFN"])]
            for r in dd.drop(columns=["depot"]).to_dict("records"):
                r.update(sid=sid, rep=0)
                out.append(r)
            allr[sid] = dict(nodes=dr["nodes"], routes={m: dr["routes"][m] for m in ["NET CVRPTW", "NFN"]})
            continue
        rows, routes = run_case(net, insts[sc["inst"] + (0,)], sc, methods=["NET CVRPTW", "NFN"])
        for r in rows:
            r.update(sid=sid, rep=0)
        out.extend(rows)
        allr[sid] = routes
        print(sid, [(r["method"], r["veh"], round(r["dist_km"], 1)) for r in rows], flush=True)
    pd.DataFrame(out).to_csv(C.RES / "scenario_routes_rep1.csv", index=False)
    pickle.dump(allr, open(C.RES / "scenario_routes_rep1.pkl", "wb"))
