"""Figures for the computation time study, the depot comparison, the scenario route maps and the
cost evaluation (supervisor comments 7, 8 and 9). Output: figures/*.png at 300 dpi."""
import _path  # noqa: F401
import pickle
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from kvrp import config as C
from kvrp.routing import Network
from kvrp.maps import RouteDrawer

plt.rcParams.update({"font.family": "DejaVu Serif", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e5e0",
                     "grid.linewidth": 0.6, "axes.edgecolor": "#52514e", "axes.axisbelow": True})
COL = {"NET CVRPTW": "#2a78d6", "NFN": "#eb6834", "EUC CVRPTW": "#1baf7a", "NET CVRP": "#eda100", "EUC CVRP": "#e87ba4"}
INK2 = "#52514e"


def fig_runtime():
    rt = pd.read_csv(C.RES / "stats_runtime_runs.csv")
    hist = pickle.load(open(C.RES / "runtime_convergence.pkl", "rb"))
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.4))
    comps = [("t_matrix_s", "Travel matrices", "#6250d6"), ("t_construct_s", "First solution (cheapest arc)", "#e87ba4"),
             ("t_descent_s", "Local search descent", "#eda100"), ("t_1pct_s", "GLS within 1 % of final", "#2a78d6"),
             ("t_best_s", "GLS best solution", "#eb6834")]
    ns = sorted(rt.n.unique())
    off = np.linspace(-0.09, 0.09, len(comps))
    ax = axs[0]
    for (c, lab, col), o in zip(comps, off):
        g = rt.groupby("n")[c]
        x = np.log10(ns) + o * 0.5
        ax.scatter(np.log10(rt.n) + o * 0.5, rt[c], s=9, color=col, alpha=0.35, edgecolor="none")
        ax.plot(x, g.mean().values, marker="o", ms=5, lw=1.8, color=col, label=lab)
    ax.set_yscale("log")
    ax.set_xticks(np.log10(ns))
    ax.set_xticklabels(ns)
    ax.set_xlabel("Customers per instance")
    ax.set_ylabel("Computation time (s, log scale)")
    ax.set_title("(a) Time components, mean and runs", fontsize=9)
    ax.legend(fontsize=6.5, frameon=False, loc="upper left")
    ax.set_ylim(top=rt[[c for c, _, _ in comps]].max().max() * 60)
    ax = axs[1]
    for n, col in [(50, "#1baf7a"), (100, "#2a78d6"), (200, "#eb6834")]:
        curves = []
        grid = np.logspace(-1.3, np.log10(60), 200)
        for r in range(C.N_REP):
            h = np.array(hist[(n, r)])
            best = np.minimum.accumulate(h[:, 1])
            final = best[-1]
            gap = (best - final) / final * 100
            # step function: objective of the best solution found so far
            idx = np.searchsorted(h[:, 0], grid, side="right") - 1
            y = np.where(idx >= 0, gap[np.clip(idx, 0, None)], np.nan)
            curves.append(y)
            ax.step(h[:, 0], gap, where="post", color=col, lw=0.5, alpha=0.3)
        cv = np.array(curves)
        ok = (~np.isnan(cv)).sum(axis=0) == cv.shape[0]
        ax.step(grid[ok], np.median(cv[:, ok], axis=0), where="post", color=col, lw=2, label=f"{n} customers (median)")
    ax.set_xscale("log")
    ax.set_xlabel("Search time (s, log scale)")
    ax.set_ylabel("Objective above final value (%)")
    ax.set_ylim(0, None)
    ax.set_title("(b) Convergence of guided local search", fontsize=9)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(C.FIG / "fig_runtime_study.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_depot_bars():
    d = pd.read_csv(C.RES / "depot_study.csv")
    depots = ["Vyttila", "Edappally", "Kaloor", "Thoppumpady"]
    meths = ["NET CVRPTW", "EUC CVRPTW", "NFN"]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.3))
    x = np.arange(len(depots))
    w = 0.26
    for ax, (c, lab) in zip(axs, [("dist_km", "Total distance (km)"), ("dur_h", "Total route duration (h)")]):
        for k, m in enumerate(meths):
            g = d[d.method == m].groupby("depot")[c]
            ax.bar(x + (k - 1) * w, g.mean().reindex(depots), width=w - 0.03, yerr=g.std().reindex(depots),
                   color=COL[m], label=m, error_kw=dict(ecolor=INK2, lw=0.8, capsize=2))
        ax.set_xticks(x)
        ax.set_xticklabels(depots, fontsize=8)
        ax.set_ylabel(lab)
    axs[0].legend(fontsize=7, frameon=False, loc="upper left")
    axs[0].set_ylim(0, d.dist_km.max() * 1.18)
    axs[1].set_ylim(0, d.dur_h.max() * 1.18)
    fig.tight_layout()
    fig.savefig(C.FIG / "fig_depot_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_depot_maps(rd):
    dr = pickle.load(open(C.RES / "depot_routes.pkl", "rb"))
    d = pd.read_csv(C.RES / "depot_study.csv")
    fig, axs = plt.subplots(2, 2, figsize=(7.2, 8.6))
    for ax, name, lab in zip(axs.flat, ["Vyttila", "Edappally", "Kaloor", "Thoppumpady"], "abcd"):
        s = dr[(name, 0)]
        rd.base(ax)
        rd.draw_routes(ax, s["nodes"], s["routes"]["NET CVRPTW"])
        r = d[(d.depot == name) & (d.rep == 0) & (d.method == "NET CVRPTW")].iloc[0]
        ax.set_title(f"({lab}) {name}: {r.veh:.0f} routes, {r.dist_km:.1f} km, {r.dur_h:.1f} h", fontsize=8.5)
        ax.grid(False)
    rd.scalebar(axs.flat[0])
    fig.tight_layout()
    fig.savefig(C.FIG / "fig_depot_route_maps.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_scenario_maps(rd):
    sr = pickle.load(open(C.RES / "scenario_routes_rep1.pkl", "rb"))
    res = pd.read_csv(C.RES / "scenario_routes_rep1.csv")
    sids = ["S01", "S03", "S07", "S08", "S09", "S11"]
    fig, axs = plt.subplots(2, 3, figsize=(7.2, 6.6))
    for ax, sid, lab in zip(axs.flat, sids, "abcdef"):
        s = sr[sid]
        rd.base(ax)
        rd.draw_routes(ax, s["nodes"], s["routes"]["NET CVRPTW"], C.SCENARIOS[sid]["cong"], lw=0.9)
        r = res[(res.sid == sid) & (res.method == "NET CVRPTW")].iloc[0]
        ax.set_title(f"({lab}) {C.SCENARIOS[sid]['label']}\n{r.veh:.0f} routes, {r.dist_km:.0f} km, {r.dur_h:.1f} h", fontsize=8)
        ax.grid(False)
    rd.scalebar(axs.flat[0])
    fig.tight_layout()
    fig.savefig(C.FIG / "fig_scenario_route_maps.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_costs():
    cs = pd.read_csv(C.RES / "costs_by_scenario.csv")
    sv = pd.read_csv(C.RES / "costs_savings.csv")
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.6), gridspec_kw=dict(width_ratios=[1, 1.25]))
    ax = axs[0]
    meths = ["NET CVRP", "NET CVRPTW", "EUC CVRPTW", "NFN"]
    b = cs[cs.sid == "S01"].set_index("method").loc[meths]
    parts = [("cost_labour", "Driver", "#2a78d6"), ("cost_depreciation", "Depreciation", "#6250d6"),
             ("cost_insurance", "Insurance", "#e87ba4"), ("cost_fuel", "Fuel", "#eb6834"),
             ("cost_maintenance", "Maintenance", "#eda100")]
    bottom = np.zeros(len(meths))
    for c, lab, col in parts:
        ax.bar(range(len(meths)), b[c], bottom=bottom, color=col, label=lab, width=0.62, edgecolor="white", linewidth=1)
        bottom += b[c].values
    for i, t in enumerate(bottom):
        ax.text(i, t + 80, f"{t:,.0f}", ha="center", fontsize=7.5)
    ax.set_xticks(range(len(meths)))
    ax.set_xticklabels([m.replace(" ", "\n") for m in meths], fontsize=7.5)
    ax.set_ylabel("Operating cost per day (INR)")
    ax.set_title("(a) Base case cost structure", fontsize=9)
    ax.legend(fontsize=6.5, frameon=False, loc="upper left", ncol=2)
    ax.set_ylim(0, bottom.max() * 1.3)
    ax = axs[1]
    s1 = sv[sv.against == "NFN"].set_index("sid")
    s2 = sv[sv.against == "EUC CVRPTW"].set_index("sid")
    sids = list(C.SCENARIOS)[::-1]
    y = np.arange(len(sids))
    for s, off, col, lab in [(s1, 0.19, COL["NFN"], "against NFN"), (s2, -0.19, COL["EUC CVRPTW"], "against EUC CVRPTW")]:
        v = s.loc[sids]
        ax.barh(y + off, v.saving_day, height=0.36, color=col, label=lab,
                xerr=[v.saving_day - v.ci_low, v.ci_high - v.saving_day], error_kw=dict(ecolor=INK2, lw=0.7, capsize=1.5))
    ax.axvline(0, color=INK2, lw=0.8)
    ax.set_yticks(y)
    ax.set_yticklabels([C.SCENARIOS[s]["label"] for s in sids], fontsize=7.5)
    ax.set_xlabel("Saving of NET CVRPTW (INR per day, 95 % CI)")
    ax.set_title("(b) Daily savings by scenario", fontsize=9)
    ax.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.13), ncol=2)
    fig.tight_layout()
    fig.savefig(C.FIG / "fig_cost_savings.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_sensitivity():
    se = pd.read_csv(C.RES / "costs_sensitivity.csv")
    se = se[se.against == "NFN"].copy()
    base = se[se.case == "Base values"].saving_year.iloc[0]
    se = se[se.case != "Base values"]
    se["delta"] = se.saving_year - base
    se = se.iloc[np.argsort(np.abs(se.delta.values))]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    y = np.arange(len(se))
    ax.barh(y, se.saving_year / 1e5, color="#2a78d6", height=0.6)
    ax.axvline(base / 1e5, color="#262624", lw=1, ls="--")
    ax.text(base / 1e5, len(se) - 0.4, f" base {base / 1e5:.2f} lakh", fontsize=7.5, va="bottom")
    for yi, v in zip(y, se.saving_year):
        ax.text(v / 1e5 + 0.03, yi, f"{v / 1e5:.2f}", va="center", fontsize=7)
    ax.set_yticks(y)
    ax.set_yticklabels(se.case, fontsize=7.5)
    ax.set_xlabel("Annual saving against NFN, base case (lakh INR, 310 delivery days)")
    ax.set_xlim(0, se.saving_year.max() / 1e5 * 1.15)
    fig.tight_layout()
    fig.savefig(C.FIG / "fig_cost_sensitivity.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    net = Network()
    rd = RouteDrawer(net)
    for f in [fig_runtime, fig_depot_bars, fig_costs, fig_sensitivity]:
        f()
        print("done", f.__name__)
    fig_depot_maps(rd)
    fig_scenario_maps(rd)
    print("maps done")
