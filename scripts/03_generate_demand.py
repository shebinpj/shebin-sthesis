"""Section 2.5: generate the 50 delivery instances (5 sets x 10 replications) and export them."""
import _path  # noqa: F401
import pickle
import pandas as pd
from kvrp import config as C
from kvrp.routing import Network
from kvrp.demand import DemandModel, instance_table

if __name__ == "__main__":
    net = Network()
    dm = DemandModel(net)
    c = dm.cells
    print(f"population cells in KMC {len(c)}, population {c['pop'].sum():,.0f}, "
          f"cells with a residential building {(c.n_buildings > 0).sum()}, "
          f"population share in such cells {c['pop'][c.n_buildings > 0].sum() / c['pop'].sum():.3f}")
    print(f"eligible residential buildings in KMC {len(dm.b)}, inside a populated cell {(dm.b.cell >= 0).sum()}")
    print(f"land area {dm.LAND.area / 1e6:.2f} km2")
    insts, rows, tabs = {}, [], []
    for (method, n), base in C.INSTANCE_SETS.items():
        for r in range(C.N_REP):
            inst = dm.make_instance(n, method, base + r)
            insts[(method, n, r)] = inst
            rows.append(dict(method=method, n=n, rep=r, seed=base + r, parcels=int(inst["q"].sum()),
                             snap_mean_m=inst["snapd"].mean(), snap_max_m=inst["snapd"].max(),
                             from_cell=sum(k == "cell" for k in inst["src"])))
            t = instance_table(inst, net)
            t.insert(0, "instance", f"{method}{n}_r{r:02d}")
            tabs.append(t)
    pickle.dump(insts, open(C.PROC / "instances.pkl", "wb"))
    pd.concat(tabs).to_csv(C.PROC / "customers_all_instances.csv", index=False)
    s = pd.DataFrame(rows)
    s.to_csv(C.RES / "instance_summary.csv", index=False)
    print(s.groupby(["method", "n"]).mean(numeric_only=True).round(2))
    c.drop(columns="geometry").to_csv(C.PROC / "population_cells.csv", index=False)
