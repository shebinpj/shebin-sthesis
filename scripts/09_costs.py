"""Financial evaluation of the routing approaches (supervisor comment 9).

Reads the scenario results (default: results/reference_run/all_results.csv, the run reported in the
thesis; pass another CSV produced by 04_run_experiments.py to use a new run) and writes
  results/costs_unit_values.csv      unit costs and sources
  results/costs_by_run.csv           cost columns for every scenario, replication and approach
  results/costs_by_scenario.csv      mean daily cost per approach and scenario
  results/costs_savings.csv          savings of NET CVRPTW against NFN and EUC CVRPTW
  results/costs_sensitivity.csv      sensitivity of the base case savings
"""
import _path  # noqa: F401
import sys
import numpy as np
import pandas as pd
from scipy import stats

from kvrp import config as C
from kvrp import costs as K

SRC = sys.argv[1] if len(sys.argv) > 1 else C.RES / "reference_run" / "all_results.csv"
CAPS = {s: v["cap"] for s, v in C.SCENARIOS.items()}
TW_APPROACHES = ["NET CVRPTW", "NFN", "EUC CVRPTW"]


def load():
    d = pd.read_csv(SRC)
    d["method"] = d["method"].str.replace("-", " ")
    inst = pd.read_csv(C.RES / "instance_summary.csv")
    key = {s: v["inst"] for s, v in C.SCENARIOS.items()}
    par = {(r.method, r.n, r.rep): r.parcels for r in inst.itertuples()}
    d["parcels"] = [par[key[s] + (r,)] for s, r in zip(d.sid, d.rep)]
    d["customers"] = [key[s][1] for s in d.sid]
    return d


def add_costs(d, p=None, labour="day"):
    c = K.cost_frame(d, CAPS, p, labour)
    late = c["n_late"].fillna(0)
    c["cost_per_parcel"] = c["cost_total"] / c["parcels"]
    c["cost_per_stop"] = c["cost_total"] / c["customers"]
    # one extra delivery attempt, at the plan's average cost per stop, for every stop served outside its slot
    c["cost_with_redelivery"] = c["cost_total"] + late * c["cost_per_stop"]
    return c


def paired(c, a, b, col="cost_total"):
    """Saving of approach a against approach b (positive = a cheaper), per scenario."""
    rows = []
    for sid in C.SCENARIOS:
        x = c[(c.sid == sid) & (c.method == a)].set_index("rep")[col]
        y = c[(c.sid == sid) & (c.method == b)].set_index("rep")[col]
        s = (y - x).dropna()
        if len(s) < 2:
            continue
        ci = stats.t.interval(0.95, len(s) - 1, loc=s.mean(), scale=s.std(ddof=1) / np.sqrt(len(s)))
        w = stats.wilcoxon(y.loc[s.index], x.loc[s.index]) if (s != 0).any() else None
        par = c[(c.sid == sid) & (c.method == a)]["parcels"].mean()
        rows.append(dict(sid=sid, label=C.SCENARIOS[sid]["label"], against=b, cost_ref=y.mean(), cost_net=x.mean(),
                         saving_day=s.mean(), ci_low=ci[0], ci_high=ci[1], saving_pct=100 * s.mean() / y.mean(),
                         saving_per_parcel=s.mean() / par, saving_year=s.mean() * K.OPERATING_DAYS,
                         wilcoxon_p=w.pvalue if w else np.nan))
    return pd.DataFrame(rows)


def sensitivity(d):
    base = d[d.sid == "S01"]
    cases = [("Base values", {}, "day"),
             ("Driver cost 14,366 INR/month (Kerala minimum wage)", {"wage_month": 14366}, "day"),
             ("Driver cost 36,700 INR/month (upper market value)", {"wage_month": 36700}, "day"),
             ("Fuel price minus 20 %", {"fuel_mult": 0.8}, "day"),
             ("Fuel price plus 20 %", {"fuel_mult": 1.2}, "day"),
             ("Real fuel economy 60 % of claimed", {"real_economy": 0.60}, "day"),
             ("Real fuel economy 90 % of claimed", {"real_economy": 0.90}, "day"),
             ("Maintenance cost half", {"maint_mult": 0.5}, "day"),
             ("Maintenance cost plus 50 %", {"maint_mult": 1.5}, "day"),
             ("Vehicle price minus 20 %", {"price_mult": 0.8}, "day"),
             ("Vehicle price plus 20 %", {"price_mult": 1.2}, "day"),
             ("Drivers paid per route hour", {}, "hour")]
    rows = []
    for name, p, lab in cases:
        c = add_costs(base, p, lab)
        for b in ["NFN", "EUC CVRPTW"]:
            s = paired(c, "NET CVRPTW", b)
            s = s[s.sid == "S01"].iloc[0]
            rows.append(dict(case=name, against=b, cost_ref=s.cost_ref, cost_net=s.cost_net, saving_day=s.saving_day,
                             saving_pct=s.saving_pct, saving_year=s.saving_year))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    d = load()
    K.unit_table().to_csv(C.RES / "costs_unit_values.csv", index=False)
    c = add_costs(d)
    c.to_csv(C.RES / "costs_by_run.csv", index=False)
    cols = ["veh", "dist_km", "dur_h", "cost_labour", "cost_depreciation", "cost_insurance", "cost_fuel",
            "cost_maintenance", "cost_total", "cost_per_parcel", "cost_with_redelivery", "fuel_l", "co2_kg", "tw_ok"]
    g = c.groupby(["sid", "method"])[cols].mean().reset_index()
    g.insert(1, "label", g.sid.map(lambda s: C.SCENARIOS[s]["label"]))
    g.to_csv(C.RES / "costs_by_scenario.csv", index=False)
    sv = pd.concat([paired(c, "NET CVRPTW", "NFN"), paired(c, "NET CVRPTW", "EUC CVRPTW"),
                    paired(c, "NET CVRPTW", "EUC CVRPTW", "cost_with_redelivery").assign(against="EUC CVRPTW with redelivery"),
                    paired(c, "NET CVRP", "EUC CVRP")])
    sv.to_csv(C.RES / "costs_savings.csv", index=False)
    co2 = paired(c, "NET CVRPTW", "NFN", "co2_kg")
    co2.to_csv(C.RES / "co2_savings_vs_nfn.csv", index=False)
    se = sensitivity(d)
    se.to_csv(C.RES / "costs_sensitivity.csv", index=False)
    pd.set_option("display.width", 200)
    print(g[g.sid == "S01"][["method", "veh", "dist_km", "cost_labour", "cost_fuel", "cost_total", "cost_per_parcel"]].round(1))
    print(sv[["sid", "against", "cost_ref", "saving_day", "ci_low", "ci_high", "saving_pct", "saving_per_parcel", "saving_year", "wilcoxon_p"]].round(3).to_string())
    print(se.round(1).to_string())
    print(co2[["sid", "cost_ref", "saving_day", "saving_pct"]].round(2))
