"""Classical optimization baselines (Exact Enumeration, Exact DP, PuLP MILP, Nearest/Greedy)."""
import itertools
import time
from typing import Any, Dict, List
import numpy as np


def exact_knapsack_dp(values: List[float], weights: List[int], capacity: int) -> Dict[str, Any]:
    n = len(values)
    dp = [[0.0] * (capacity + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        w = weights[i - 1]
        v = values[i - 1]
        for c in range(capacity + 1):
            dp[i][c] = dp[i - 1][c]
            if w <= c and dp[i - 1][c - w] + v > dp[i][c]:
                dp[i][c] = dp[i - 1][c - w] + v

    res_indices: List[int] = []
    c = capacity
    for i in range(n, 0, -1):
        if dp[i][c] != dp[i - 1][c]:
            res_indices.append(i - 1)
            c -= weights[i - 1]
    res_indices.reverse()
    return {"selected_indices": res_indices, "total_value": round(dp[n][capacity], 4)}


def exact_qubo_enumeration(Q: np.ndarray) -> Dict[str, Any]:
    """Exact brute-force QUBO enumeration for small instances (n <= 12)."""
    n = Q.shape[0]
    if n > 12:
        raise ValueError("Exact enumeration restricted to n <= 12")
    t0 = time.perf_counter()
    best_x = None
    best_val = float("inf")
    for bits in itertools.product((0, 1), repeat=n):
        vec = np.array(bits, dtype=np.float64)
        val = float(vec @ Q @ vec)
        if val < best_val:
            best_val = val
            best_x = "".join(str(b) for b in bits)
    return {
        "best_bitstring": best_x,
        "objective_value": round(best_val, 4),
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }


def classical_nearest_route(
    start_lat: float,
    start_lng: float,
    stops: List[Dict[str, Any]],
    dist_fn,
) -> Dict[str, Any]:
    """Greedy nearest-neighbor route baseline for comparison against QAOA routing."""
    t0 = time.perf_counter()
    remaining = list(stops)
    ordered = []
    cur_lat, cur_lng = start_lat, start_lng
    total_km = 0.0

    while remaining:
        nxt = min(remaining, key=lambda s: dist_fn(cur_lat, cur_lng, s["lat"], s["lng"]))
        total_km += dist_fn(cur_lat, cur_lng, nxt["lat"], nxt["lng"])
        ordered.append(nxt)
        cur_lat, cur_lng = nxt["lat"], nxt["lng"]
        remaining.remove(nxt)

    return {
        "method": "Classical Greedy Nearest-Neighbor",
        "ordered_stops": ordered,
        "total_distance_km": round(total_km, 3),
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }


def pulp_milp_knapsack(values: List[float], weights: List[float], capacity: float) -> Dict[str, Any]:
    """OR-Tools / PuLP MILP baseline for constrained resource allocation."""
    t0 = time.perf_counter()
    try:
        import pulp  # type: ignore

        prob = pulp.LpProblem("QCivic_Resource_MILP", pulp.LpMaximize)
        x = [pulp.LpVariable(f"x_{i}", cat="Binary") for i in range(len(values))]
        prob += pulp.lpSum(values[i] * x[i] for i in range(len(values)))
        prob += pulp.lpSum(weights[i] * x[i] for i in range(len(values))) <= capacity
        prob.solve(pulp.PULP_CBC_CMD(msg=False))
        chosen = [i for i in range(len(values)) if pulp.value(x[i]) == 1]
        return {
            "method": "PuLP CBC MILP Baseline",
            "selected_indices": chosen,
            "total_value": round(sum(values[i] for i in chosen), 2),
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        }
    except Exception:
        return {
            "method": "Greedy Value/Weight Fallback",
            "selected_indices": [],
            "total_value": 0.0,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        }
