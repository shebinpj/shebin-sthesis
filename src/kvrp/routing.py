"""Travel cost matrices (Section 2.6), routing models and baselines (Sections 2.7 and 2.8),
and the common schedule evaluator used for every approach."""
import math
import time
import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import dijkstra
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from . import config as C

HORIZON = C.HORIZON


class Network:
    """Sparse adjacency matrices of the validated network (length and fastest-path travel time)."""

    def __init__(self, path=None):
        A = np.load(path or C.PROC / "net_arrays.npz", allow_pickle=True)
        self.N = int(A["N"])
        self.X, self.Y = A["X"], A["Y"]
        self.lon, self.lat = A["lon"], A["lat"]
        self.node_ids = A["node_ids"]
        mk = lambda u, v, w: sparse.csr_matrix((w, (u, v)), shape=(self.N, self.N))
        self.LEN = mk(A["len_u"], A["len_v"], A["len_w"])
        self.TIME, self.TLEN = {}, {}
        for sc in C.CONG:
            self.TIME[sc] = mk(A[f"{sc}_u"], A[f"{sc}_v"], A[f"{sc}_t"])
            self.TLEN[sc] = mk(A[f"{sc}_u"], A[f"{sc}_v"], A[f"{sc}_l"])
        self.depot = self.index_of(C.DEPOT_OSMID)

    def index_of(self, osmid):
        return int(np.where(self.node_ids == osmid)[0][0])

    def nearest(self, x, y):
        """Index of the nearest network node to UTM point(s)."""
        from scipy.spatial import cKDTree
        if not hasattr(self, "_tree"):
            self._tree = cKDTree(np.c_[self.X, self.Y])
        return self._tree.query(np.c_[np.atleast_1d(x), np.atleast_1d(y)])

    def shortest_length_matrix(self, nodes):
        nodes = np.asarray(nodes)
        return dijkstra(self.LEN, directed=True, indices=nodes)[:, nodes]

    def fastest_matrices(self, nodes, sc="normal"):
        """Travel time (s) on the fastest path and the length (m) of that same path."""
        nodes = np.asarray(nodes)
        T, P = dijkstra(self.TIME[sc], directed=True, indices=nodes, return_predecessors=True)
        TL = self.TLEN[sc]
        n = len(nodes)
        Lm = np.zeros((n, n))
        for a in range(n):
            pred, src, cache = P[a], nodes[a], {}
            for b in range(n):
                tgt = nodes[b]
                if tgt == src:
                    continue
                path, cur = [], tgt
                while cur != src and cur not in cache:
                    path.append(cur)
                    cur = pred[cur]
                base = 0.0 if cur == src else cache[cur]
                for node in reversed(path):
                    base += TL[pred[node], node]
                    cache[node] = base
                Lm[a, b] = cache[tgt]
        return T[:, nodes], Lm

    def path_nodes(self, a, b, sc="normal"):
        """Node indices of the fastest path from node a to node b (for drawing routes)."""
        _, P = dijkstra(self.TIME[sc], directed=True, indices=[a], return_predecessors=True)
        path, cur = [b], b
        while cur != a:
            cur = P[0, cur]
            path.append(cur)
        return path[::-1]

    def euclid_matrix(self, nodes):
        nodes = np.asarray(nodes)
        dx = self.X[nodes][:, None] - self.X[nodes][None, :]
        dy = self.Y[nodes][:, None] - self.Y[nodes][None, :]
        return np.sqrt(dx * dx + dy * dy)


# ------------------------------------------------------------------ schedule evaluation
def best_departure(seq, T, svc, tw):
    """Latest departure delay that keeps every window and the shift end feasible (minimises route duration)."""
    def run(dep):
        t, prev, W = dep, 0, 0.0
        for c in seq:
            a = t + T[prev, c]
            e, l = tw[c]
            if a > l + 1e-9:
                return None
            b = max(a, e)
            W += b - a
            t = b + svc[c]
            prev = c
        return None if t + T[prev, 0] > HORIZON + 1e-9 else W
    W0 = run(0.0)
    if W0 is None or W0 <= 0:
        return 0.0
    lo, hi = 0.0, W0
    if run(hi) is not None:
        return hi
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if run(mid) is not None else (lo, mid)
    return lo


def simulate(seq, T, D, svc, tw, demand, depart, wait_allowed=True):
    """Execute one route on the network matrices and record distance, time components and punctuality."""
    t, prev = depart, 0
    r = dict(dist=0.0, drive=0.0, wait=0.0, serv=0.0, late=[], ontime=0, early=0, load=0, starts=[])
    for c in seq:
        r["drive"] += T[prev, c]
        r["dist"] += D[prev, c]
        a = t + T[prev, c]
        b = a
        if tw is not None:
            e, l = tw[c]
            if wait_allowed:
                b = max(a, e)
                r["wait"] += b - a
            if b > l + 1e-6:
                r["late"].append(b - l)
            elif b < e - 1e-6:
                r["early"] += 1
            else:
                r["ontime"] += 1
        r["starts"].append(b)
        r["serv"] += svc[c]
        t = b + svc[c]
        prev = c
        r["load"] += demand[c]
    r["drive"] += T[prev, 0]
    r["dist"] += D[prev, 0]
    end = t + T[prev, 0]
    r.update(start=depart, end=end, dur=end - depart, n=len(seq), overtime=max(0.0, end - HORIZON))
    return r


def summarize(sims, cap):
    n = sum(s["n"] for s in sims)
    durs = np.array([s["dur"] for s in sims])
    late = [x for s in sims for x in s["late"]]
    return dict(
        veh=len(sims), dist_km=sum(s["dist"] for s in sims) / 1000, drive_h=sum(s["drive"] for s in sims) / 3600,
        serv_h=sum(s["serv"] for s in sims) / 3600, wait_h=sum(s["wait"] for s in sims) / 3600,
        dur_h=durs.sum() / 3600, max_dur_h=durs.max() / 3600, min_dur_h=durs.min() / 3600,
        cv_dur=durs.std() / durs.mean() if len(durs) > 1 else 0.0,
        util_mean=float(np.mean([s["load"] / cap for s in sims])),
        fleet_util=sum(s["load"] for s in sims) / (len(sims) * cap),
        tw_ok=sum(s["ontime"] for s in sims) / n * 100, n_late=len(late), n_early=sum(s["early"] for s in sims),
        late_mean_min=float(np.mean(late) / 60) if late else 0.0, late_max_min=max(late) / 60 if late else 0.0,
        overtime_routes=sum(1 for s in sims if s["overtime"] > 0),
        overtime_max_min=max(s["overtime"] for s in sims) / 60, cust_per_route=n / len(sims))


# ------------------------------------------------------------------ OR-Tools models
def solve_ortools(Dplan, Tplan, demand, cap, svc, tw, time_limit, fixed_cost=C.FIXED_VEHICLE_COST,
                  nveh=None, span_coef=0, first_only=False):
    """CVRP (tw=None) or CVRPTW solved with PATH_CHEAPEST_ARC and guided local search.

    Returns the routes (lists of matrix indices, depot 0 excluded), the objective, the wall time,
    the time at which the best solution was found and the full improvement history.
    """
    n = len(demand)
    Di = np.rint(Dplan).astype(np.int64)
    Ti = np.rint(Tplan).astype(np.int64)
    S = np.rint(svc).astype(np.int64)
    if nveh is None:
        nveh = min(n - 1, math.ceil(int(sum(demand)) / cap) + math.ceil((n - 1) / 12) + 2)
    man = pywrapcp.RoutingIndexManager(n, nveh, 0)
    R = pywrapcp.RoutingModel(man)
    di = R.RegisterTransitCallback(lambda i, j: int(Di[man.IndexToNode(i), man.IndexToNode(j)]))
    R.SetArcCostEvaluatorOfAllVehicles(di)

    def tcb(i, j):
        a, b = man.IndexToNode(i), man.IndexToNode(j)
        return int(Ti[a, b] + S[a])
    ti = R.RegisterTransitCallback(tcb)
    R.AddDimension(ti, HORIZON, HORIZON, False, "Time")
    td = R.GetDimensionOrDie("Time")
    qi = R.RegisterUnaryTransitCallback(lambda i: int(demand[man.IndexToNode(i)]))
    R.AddDimensionWithVehicleCapacity(qi, 0, [int(cap)] * nveh, True, "Cap")
    R.SetFixedCostOfAllVehicles(int(fixed_cost))
    if span_coef > 0:
        td.SetSpanCostCoefficientForAllVehicles(int(span_coef))
    if tw is not None:
        for c in range(1, n):
            e, l = tw[c]
            td.CumulVar(man.NodeToIndex(c)).SetRange(int(e), int(l))
    else:
        for v in range(nveh):
            td.CumulVar(R.Start(v)).SetRange(0, 0)
    for v in range(nveh):
        td.CumulVar(R.End(v)).SetRange(0, HORIZON)
        R.AddVariableMinimizedByFinalizer(td.CumulVar(R.End(v)))
        R.AddVariableMaximizedByFinalizer(td.CumulVar(R.Start(v)))
    p = pywrapcp.DefaultRoutingSearchParameters()
    p.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    if not first_only:
        p.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        p.time_limit.FromMilliseconds(int(time_limit * 1000))
    hist, t0 = [], time.perf_counter()
    R.AddAtSolutionCallback(lambda: hist.append((time.perf_counter() - t0, R.CostVar().Max())))
    sol = R.SolveWithParameters(p)
    wall = time.perf_counter() - t0
    if sol is None:
        return None
    routes = []
    for v in range(nveh):
        i = sol.Value(R.NextVar(R.Start(v)))
        seq = []
        while not R.IsEnd(i):
            seq.append(man.IndexToNode(i))
            i = sol.Value(R.NextVar(i))
        if seq:
            routes.append(seq)
    best = sol.ObjectiveValue()
    ttb = next((t for t, c in hist if c <= best), wall)
    return dict(routes=routes, obj=best, wall=wall, ttb=ttb, nsol=len(hist), hist=hist,
                first_obj=hist[0][1] if hist else None, first_t=hist[0][0] if hist else None)


def nfn(D, T, demand, cap, svc, tw):
    """Time-oriented nearest feasible neighbour (Solomon, 1987): next customer = earliest feasible service start."""
    t_start = time.perf_counter()
    n = len(demand)
    left, routes = set(range(1, n)), []
    while left:
        seq, t, prev, load = [], 0.0, 0, 0
        while True:
            best = None
            for c in left:
                if load + demand[c] > cap:
                    continue
                a = t + T[prev, c]
                e, l = tw[c] if tw is not None else (0, HORIZON)
                if a > l:
                    continue
                b = max(a, e)
                if b + svc[c] + T[c, 0] > HORIZON:
                    continue
                key = (b, D[prev, c])
                if best is None or key < best[0]:
                    best = (key, c, b)
            if best is None:
                break
            _, c, b = best
            seq.append(c)
            left.discard(c)
            load += demand[c]
            t = b + svc[c]
            prev = c
        if not seq:
            raise RuntimeError("customer cannot be served within the shift")
        routes.append(seq)
    return dict(routes=routes, wall=time.perf_counter() - t_start)
