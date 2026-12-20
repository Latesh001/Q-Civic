"""Quantum Weighted Graph Partitioning via Max-Cut + Balance Penalty QUBO and QAOA."""
import time
from typing import Any, Dict, List
import numpy as np

from .qaoa_solver import solve_qubo_with_qaoa


def build_balanced_graph_partition_qubo(
    nodes: List[Dict[str, Any]],
    adjacency: np.ndarray,
    balance_penalty: float | None = None,
) -> np.ndarray:
    """
    Partitions N nodes into 2 balanced municipal service zones (x_i in {0, 1}):
    Minimizes cross-zone cut weight (sum w_ij (x_i - x_j)^2) + P * (sum x_i - N/2)^2
    (Wait: minimizing cross-zone travel means keeping strongly connected/nearby nodes together!)
    Note: Nearby complaints have HIGH similarity weight w_ij = 1 / (dist_km + 0.2), so minimizing
    cut weight keeps nearby complaints in the SAME zone, reducing cross-zone travel!
    """
    n = len(nodes)
    avg_w = float(np.mean(adjacency)) if adjacency.size else 1.0
    P = balance_penalty if balance_penalty is not None else max(2.0, avg_w * 2.5)
    Q = np.zeros((n, n), dtype=np.float64)

    # Minimize cut weight: sum_{i<j} w_ij * (x_i + x_j - 2 x_i x_j)
    for i in range(n):
        for j in range(i + 1, n):
            w = float(adjacency[i, j])
            if w <= 0:
                continue
            Q[i, i] += w
            Q[j, j] += w
            Q[i, j] -= w
            Q[j, i] -= w

    # Balance penalty: P * (sum x_i - n/2)^2 = P * (sum x_i^2 + 2 sum_{i<j} x_i x_j - n sum x_i + n^2/4)
    for i in range(n):
        Q[i, i] += P * (1.0 - n)
        for j in range(i + 1, n):
            Q[i, j] += P
            Q[j, i] += P

    return Q


def solve_quantum_graph_partition(
    nodes: List[Dict[str, Any]],
    adjacency: np.ndarray,
    shots: int = 512,
    timeout_seconds: float = 12.0,
) -> Dict[str, Any]:
    n = len(nodes)
    Q = build_balanced_graph_partition_qubo(nodes, adjacency)

    def feasibility_fn(bs: str) -> bool:
        ones = bs.count("1")
        return 1 <= ones <= n - 1 and abs(ones - (n - ones)) <= max(2, n // 3)

    qaoa_res = solve_qubo_with_qaoa(
        Q=Q,
        feasibility_fn=feasibility_fn,
        p_layers=2,
        shots=shots,
        max_iter=30,
        timeout_seconds=timeout_seconds,
    )

    best_bs = qaoa_res["best_bitstring"] or ("0" * (n // 2) + "1" * (n - n // 2))
    zone_a = [nodes[i] for i in range(n) if best_bs[i] == "0"]
    zone_b = [nodes[i] for i in range(n) if best_bs[i] == "1"]

    cut_weight = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            if best_bs[i] != best_bs[j]:
                cut_weight += float(adjacency[i, j])

    # Classical greedy Kernighan-Lin style swap baseline
    t0 = time.perf_counter()
    classical_assign = [0 if i < n // 2 else 1 for i in range(n)]
    improved = True
    while improved:
        improved = False
        for i in range(n):
            for j in range(i + 1, n):
                if classical_assign[i] == classical_assign[j]:
                    continue
                def _cut(assign: List[int]) -> float:
                    return sum(float(adjacency[a, b]) for a in range(n) for b in range(a + 1, n) if assign[a] != assign[b])
                cur_c = _cut(classical_assign)
                classical_assign[i], classical_assign[j] = classical_assign[j], classical_assign[i]
                new_c = _cut(classical_assign)
                if new_c < cur_c - 1e-6:
                    improved = True
                else:
                    classical_assign[i], classical_assign[j] = classical_assign[j], classical_assign[i]
    classical_cut = sum(float(adjacency[a, b]) for a in range(n) for b in range(a + 1, n) if classical_assign[a] != classical_assign[b])
    classical_ms = (time.perf_counter() - t0) * 1000.0

    gap_pct = 0.0
    if classical_cut > 0:
        gap_pct = round(max(0.0, (cut_weight - classical_cut) / classical_cut) * 100.0, 2)

    edges_out = [
        {"source": nodes[i]["id"], "target": nodes[j]["id"], "weight": round(float(adjacency[i, j]), 3)}
        for i in range(n)
        for j in range(i + 1, n)
        if adjacency[i, j] > 0.05
    ]

    return {
        "qaoa": qaoa_res,
        "qubo_matrix": np.round(Q, 3).tolist(),
        "weighted_graph": {"nodes": nodes, "edges": edges_out},
        "partitions": {"zone_0": zone_a, "zone_1": zone_b},
        "quantum_cut_weight": round(cut_weight, 3),
        "classical_baseline": {
            "method": "Classical 2-Opt Balanced Graph Partitioning",
            "cut_weight": round(classical_cut, 3),
            "execution_time_ms": round(classical_ms, 3),
        },
        "optimality_gap_pct": gap_pct,
    }
