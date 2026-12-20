"""Quantum Knapsack solver using slack binary variables + QUBO + QAOA / exact DP baseline."""
import math
import time
from typing import Any, Dict, List
import numpy as np

from .qaoa_solver import solve_qubo_with_qaoa
from .classical_baselines import exact_knapsack_dp


def build_knapsack_qubo(
    values: List[float],
    weights: List[int],
    capacity: int,
    penalty: float | None = None,
) -> Dict[str, Any]:
    """
    Encodes:
        maximize sum_i v_i x_i  subject to  sum_i w_i x_i <= C
    as QUBO minimization:
        min -sum_i v_i x_i + P * (sum_i w_i x_i + sum_k 2^k s_k - C)^2
    """
    n_items = len(values)
    cap = max(1, int(capacity))
    n_slack = max(1, int(math.floor(math.log2(cap))) + 1)
    total_vars = n_items + n_slack
    P = penalty if penalty is not None else (max(values, default=10.0) * 1.6 + 5.0)

    # Coefficients c_m in linear constraint (sum c_m z_m - cap)^2
    coeffs = [float(w) for w in weights] + [float(2 ** k) for k in range(n_slack)]
    Q = np.zeros((total_vars, total_vars), dtype=np.float64)

    for i in range(n_items):
        Q[i, i] -= float(values[i])

    for i in range(total_vars):
        Q[i, i] += P * (coeffs[i] ** 2 - 2.0 * cap * coeffs[i])
        for j in range(i + 1, total_vars):
            val = 2.0 * P * coeffs[i] * coeffs[j]
            Q[i, j] += val * 0.5
            Q[j, i] += val * 0.5

    return {
        "Q": Q,
        "n_items": n_items,
        "n_slack": n_slack,
        "capacity": cap,
        "penalty": round(P, 3),
    }


def solve_quantum_knapsack(
    items: List[Dict[str, Any]],
    capacity: int,
    shots: int = 512,
    max_qubits: int = 12,
    timeout_seconds: float = 12.0,
) -> Dict[str, Any]:
    """
    Solves a constrained job/waste-bin/material selection knapsack problem.
    Scales weights into integer units so slack qubit count fits within max_qubits.
    """
    # Scale weights cleanly to fit slack qubits within max_qubits
    max_item_qubits = min(len(items), max(2, max_qubits - 4))
    sub_items = items[:max_item_qubits]
    raw_weights = [max(1.0, float(it["weight"])) for it in sub_items]
    values = [float(it["value"]) for it in sub_items]

    # Compress capacity to integer grid [1..15] so slack takes at most 4 qubits
    scale = max(1.0, float(capacity) / 12.0)
    int_cap = max(2, int(round(capacity / scale)))
    int_weights = [max(1, int(round(w / scale))) for w in raw_weights]

    form = build_knapsack_qubo(values, int_weights, int_cap)
    Q = form["Q"]
    n_items = form["n_items"]

    def feasibility_fn(bs: str) -> bool:
        sel = [int(b) for b in bs[:n_items]]
        used_raw = sum(raw_weights[i] for i, s in enumerate(sel) if s == 1)
        return used_raw <= capacity + 1e-6

    qaoa_res = solve_qubo_with_qaoa(
        Q=Q,
        feasibility_fn=feasibility_fn,
        p_layers=2,
        shots=shots,
        max_iter=30,
        timeout_seconds=timeout_seconds,
    )

    best_bs = qaoa_res["best_bitstring"] or ("0" * Q.shape[0])
    chosen_indices = [i for i in range(n_items) if best_bs[i] == "1"]
    total_value = sum(values[i] for i in chosen_indices)
    total_weight = sum(raw_weights[i] for i in chosen_indices)
    is_feasible = total_weight <= capacity + 1e-6

    # Classical exact DP baseline
    t0 = time.perf_counter()
    dp_res = exact_knapsack_dp(values, int_weights, int_cap)
    dp_ms = (time.perf_counter() - t0) * 1000.0
    dp_value = sum(values[i] for i in dp_res["selected_indices"])

    gap_pct = 0.0
    if dp_value > 0:
        gap_pct = round(max(0.0, (dp_value - total_value) / dp_value) * 100.0, 2)

    return {
        "qaoa": qaoa_res,
        "qubo_matrix": np.round(Q, 3).tolist(),
        "selected_items": [sub_items[i] for i in chosen_indices],
        "selected_indices": chosen_indices,
        "quantum_total_value": round(total_value, 2),
        "quantum_total_weight": round(total_weight, 2),
        "capacity_limit": capacity,
        "is_feasible": is_feasible,
        "classical_baseline": {
            "method": "Exact Dynamic Programming",
            "selected_indices": dp_res["selected_indices"],
            "total_value": round(dp_value, 2),
            "execution_time_ms": round(dp_ms, 3),
        },
        "optimality_gap_pct": gap_pct,
    }
