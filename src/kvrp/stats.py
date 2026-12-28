"""Statistical analysis (Section 2.11).

diversion_pairs / diversion_tests   network against Euclidean distance (Wilcoxon signed rank,
                                    Kruskal-Wallis with Dunn-Holm, Friedman, OLS with clustered SE)
paired_tests                        NFN against NET CVRPTW per scenario (exact Wilcoxon signed rank, n = 10)
euclid_planning                     executed cost of Euclidean planning against network planning
ward_validation                     Spearman correlation of ward shares of customers and population
runtime_tests                       computation time of the optimisation (mean, 95 % CI, scaling, test
                                    against an operational planning limit)
"""
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from shapely.ops import unary_union
from scipy import stats

from . import config as CFG

CATS = ["No barrier", "Railway only", "Water only", "Water and railway"]


def _z_r(stat, n):
    mu = n * (n + 1) / 4
    sd = np.sqrt(n * (n + 1) * (2 * n + 1) / 24)
    z = (stat - mu) / sd
    return z, z / np.sqrt(n)


# ---------------------------------------------------------------- network diversion
def barrier_layers():
    lay = CFG.PROC / "kochi_layers.gpkg"
    w = gpd.read_file(lay, layer="water_polygons")
    w = w[w.kind == "water"].to_crs(CFG.UTM)
    major = unary_union(w[w.area / 1e4 >= 50].geometry.buffer(0))
    rf = gpd.read_file(lay, layer="rail_ferry")
    rf = rf[(rf.rail == "rail") & (rf.service.fillna("").isin(["", "None"]))].to_crs(CFG.UTM)
    return major, unary_union(rf.geometry)


def diversion_pairs(net, insts, min_euc=100):
    MW, RL = barrier_layers()
    shapely.prepare(MW)
    shapely.prepare(RL)
    rows = []
    for r in range(CFG.N_REP):
        nodes = insts[("pop", 100, r)]["nodes"]
        D = net.shortest_length_matrix(nodes)
        E = net.euclid_matrix(nodes)
        I, J = np.triu_indices(len(nodes), 1)
        rows.append(pd.DataFrame(dict(rep=r, i=I, j=J, ni=nodes[I], nj=nodes[J], euc=E[I, J], net=D[I, J])))
    df = pd.concat(rows, ignore_index=True)
    df = df[df.euc >= min_euc].copy()
    a = np.c_[net.X[df.ni], net.Y[df.ni]]
    b = np.c_[net.X[df.nj], net.Y[df.nj]]
    segs = shapely.linestrings(np.stack([a, b], axis=1))
    df["water"] = shapely.intersects(segs, MW)
    df["rail"] = shapely.intersects(segs, RL)
    df["cat"] = np.select([df.water & df.rail, df.water, df.rail], ["Water and railway", "Water only", "Railway only"], "No barrier")
    df["DI"] = df.net / df.euc
    df["under_pct"] = (df.net - df.euc) / df.net * 100
    df["depot_pair"] = df.i == 0
    return df


def diversion_tests(df):
    import scikit_posthocs as sp
    import statsmodels.formula.api as smf
    n = len(df)
    w = stats.wilcoxon(df.net, df.euc, alternative="greater", method="approx")
    z, r = _z_r(w.statistic, n)
    out = dict(overall=dict(n_pairs=n, median_DI=df.DI.median(), q1=df.DI.quantile(.25), q3=df.DI.quantile(.75),
                            mean_DI=df.DI.mean(), median_under_pct=df.under_pct.median(),
                            share_DI_gt_1_5=(df.DI > 1.5).mean() * 100, share_DI_gt_2=(df.DI > 2).mean() * 100,
                            W=w.statistic, p=w.pvalue, z=z, r=r, ratio_of_sums=df.net.sum() / df.euc.sum()))
    cats = []
    for c in CATS:
        x = df[df.cat == c]
        cats.append(dict(cat=c, n=len(x), share_pct=len(x) / n * 100, euc_km=x.euc.median() / 1000,
                         net_km=x.net.median() / 1000, DI_median=x.DI.median(), DI_q1=x.DI.quantile(.25),
                         DI_q3=x.DI.quantile(.75), under_pct=x.under_pct.median(), DI_gt_1_5_pct=(x.DI > 1.5).mean() * 100))
    kw = stats.kruskal(*[df[df.cat == c].DI for c in CATS])
    out["kruskal"] = dict(H=kw.statistic, p=kw.pvalue, eps2=kw.statistic / (n - 1))
    dunn = sp.posthoc_dunn(df, val_col="DI", group_col="cat", p_adjust="holm").loc[CATS, CATS]
    rep = df.groupby(["rep", "cat"]).DI.median().unstack()[CATS]
    fr = stats.friedmanchisquare(*[rep[c] for c in CATS])
    out["friedman"] = dict(chi2=fr.statistic, p=fr.pvalue)
    d2 = df.assign(lnDI=np.log(df.DI), lneuc=np.log(df.euc / 1000),
                   cat=pd.Categorical(df.cat, categories=CATS))
    m = smf.ols("lnDI ~ C(cat) + lneuc", data=d2).fit(cov_type="cluster", cov_kwds={"groups": d2["rep"]})
    reg = pd.DataFrame(dict(coef=m.params, se=m.bse, p=m.pvalues, pct_effect=(np.exp(m.params) - 1) * 100))
    out["ols_r2"] = m.rsquared
    return out, pd.DataFrame(cats), dunn, reg


# ---------------------------------------------------------------- routing approaches
def paired_tests(R, a="NFN", b="NET CVRPTW"):
    """a is the reference (expected longer); one sided exact Wilcoxon signed rank per scenario."""
    out = []
    for s in list(CFG.SCENARIOS) + ["ALL"]:
        A = R[R.method == a] if s == "ALL" else R[(R.sid == s) & (R.method == a)]
        B = R[R.method == b] if s == "ALL" else R[(R.sid == s) & (R.method == b)]
        A, B = A.set_index(["sid", "rep"]), B.set_index(["sid", "rep"])
        idx = A.index.intersection(B.index)
        A, B = A.loc[idx], B.loc[idx]
        row = dict(sid=s, n=len(idx))
        for col in ["dist_km", "dur_h"]:
            d = A[col] - B[col]
            w = stats.wilcoxon(A[col], B[col], alternative="greater", method="approx" if s == "ALL" else "exact")
            z, r = _z_r(w.statistic, len(d))
            sav = d / A[col] * 100
            row.update({f"{col}_{a}": A[col].mean(), f"{col}_{b}": B[col].mean(), f"{col}_saving_median_pct": sav.median(),
                        f"{col}_saving_min_pct": sav.min(), f"{col}_saving_max_pct": sav.max(), f"{col}_W": w.statistic,
                        f"{col}_p": w.pvalue, f"{col}_r": r, f"{col}_wins": int((d > 0).sum())})
        out.append(row)
    return pd.DataFrame(out)


def euclid_planning(R):
    rows = []
    for s in CFG.SCENARIOS:
        for e, n in [("EUC CVRPTW", "NET CVRPTW"), ("EUC CVRP", "NET CVRP")]:
            A = R[(R.sid == s) & (R.method == e)].set_index("rep")
            B = R[(R.sid == s) & (R.method == n)].set_index("rep")
            if not len(A) or not len(B):
                continue
            rows.append(dict(sid=s, method=e, plan_km=A.plan_km.mean(), exec_km=A.dist_km.mean(),
                             plan_gap_pct=((A.dist_km - A.plan_km) / A.dist_km * 100).mean(),
                             excess_dist_pct=((A.dist_km - B.dist_km) / B.dist_km * 100).mean(),
                             excess_dur_pct=((A.dur_h - B.dur_h) / B.dur_h * 100).mean(), on_time_pct=A.tw_ok.mean(),
                             late_stops=A.n_late.mean(), p_excess=stats.wilcoxon(A.dist_km, B.dist_km, alternative="greater").pvalue))
    return pd.DataFrame(rows)


def ward_validation(insts, net):
    from .demand import DemandModel  # noqa: F401  (layers only)
    import rasterio
    from rasterio.transform import xy
    wards = gpd.read_file(CFG.PROC / "kochi_layers.gpkg", layer="wards").to_crs(CFG.UTM)
    cells = pd.read_csv(CFG.PROC / "population_cells.csv")
    src = rasterio.open(CFG.RAW_FILES["pop"])
    xs, ys = xy(src.transform, cells.r.values, cells.c.values)
    cg = gpd.GeoDataFrame(cells, geometry=gpd.points_from_xy(xs, ys), crs=src.crs).to_crs(CFG.UTM)
    wp = gpd.sjoin(cg, wards[["osm_id", "geometry"]], predicate="within").groupby("osm_id")["pop"].sum()
    pop_share = wp / wp.sum() * 100
    res = {}
    for (m, n), _ in CFG.INSTANCE_SETS.items():
        counts = []
        for r in range(CFG.N_REP):
            p = insts[(m, n, r)]["pts"]
            g = gpd.GeoDataFrame(geometry=gpd.points_from_xy(p[:, 0], p[:, 1]), crs=CFG.UTM)
            counts.append(gpd.sjoin(g, wards[["osm_id", "geometry"]], predicate="within")["osm_id"].value_counts())
        wc = pd.concat(counts, axis=1).fillna(0).sum(axis=1)
        cs = (wc / wc.sum() * 100).reindex(pop_share.index).fillna(0)
        rho = stats.spearmanr(pop_share.values, cs.values)
        res[f"{m}{n}"] = dict(rho=rho.statistic, p=rho.pvalue, mae_pct_points=float(np.mean(np.abs(cs - pop_share))))
    return res, pop_share


# ---------------------------------------------------------------- computation time
def boot_ci(x, n_boot=10000, seed=1, level=0.95):
    """Percentile bootstrap confidence interval of the mean (time data are right skewed)."""
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    m = rng.choice(x, (n_boot, len(x)), replace=True).mean(axis=1)
    a = (1 - level) / 2
    return float(np.quantile(m, a)), float(np.quantile(m, 1 - a))


def runtime_tests(rt, limits=(60.0, 300.0)):
    """Summary and tests of the optimisation time by problem size.

    planning time = travel matrix time + time until guided local search is within 1 % of its final objective.
    For every size the mean planning time is tested against operational limits (one sided t test and
    Wilcoxon signed rank test, H1: mean or median below the limit).
    """
    rt = rt.copy()
    rt["t_plan_s"] = rt.t_matrix_s + rt.t_1pct_s
    rt["gap_construct_pct"] = (rt.obj_construct - rt.obj_final) / rt.obj_final * 100
    rt["gap_descent_pct"] = (rt.obj_descent - rt.obj_final) / rt.obj_final * 100
    rows = []
    for n, g in rt.groupby("n"):
        row = dict(n=n, reps=len(g))
        for c in ["t_matrix_s", "t_nfn_s", "t_construct_s", "t_descent_s", "t_1pct_s", "t_01pct_s", "t_best_s", "t_plan_s"]:
            x = g[c]
            lo, hi = boot_ci(x)
            row.update({f"{c}_mean": x.mean(), f"{c}_sd": x.std(ddof=1), f"{c}_median": x.median(),
                        f"{c}_ci_low": lo, f"{c}_ci_high": hi, f"{c}_max": x.max()})
        row["gap_construct_pct_mean"] = g.gap_construct_pct.mean()
        row["gap_descent_pct_mean"] = g.gap_descent_pct.mean()
        row["upper95_plan_s"] = g.t_plan_s.mean() + stats.t.ppf(0.95, len(g) - 1) * g.t_plan_s.std(ddof=1) / np.sqrt(len(g))
        for lim in limits:
            tt = stats.ttest_1samp(g.t_plan_s, lim, alternative="less")
            row[f"t_stat_{int(lim)}"] = tt.statistic
            row[f"p_t_below_{int(lim)}"] = tt.pvalue
            row[f"p_wilcoxon_below_{int(lim)}"] = stats.wilcoxon(g.t_plan_s - lim, alternative="less").pvalue
            row[f"runs_below_{int(lim)}"] = int((g.t_plan_s < lim).sum())
        rows.append(row)
    summ = pd.DataFrame(rows)
    tests = {}
    for c in ["t_matrix_s", "t_construct_s", "t_descent_s", "t_1pct_s", "t_plan_s"]:
        kw = stats.kruskal(*[g[c].values for _, g in rt.groupby("n")])
        x, y = np.log(rt.n), np.log(rt[c].clip(lower=1e-3))
        lr = stats.linregress(x, y)
        tcrit = stats.t.ppf(0.975, len(rt) - 2)
        tests[c] = dict(kruskal_H=kw.statistic, kruskal_p=kw.pvalue, loglog_slope=lr.slope,
                        slope_ci_low=lr.slope - tcrit * lr.stderr, slope_ci_high=lr.slope + tcrit * lr.stderr,
                        loglog_r2=lr.rvalue ** 2, spearman_rho=stats.spearmanr(rt.n, rt[c]).statistic)
    return rt, summ, tests
