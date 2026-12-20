"""
Additional Q-Civic Quantum Optimization Modules:
  1. Quantum Multi-Department Joint Budget & SLA Allocation (QAOA + Slack QUBO vs PuLP MILP)
  2. Quantum Critical Hazard Emergency Prioritization & Response Routing (QAOA + Waiting-Time SLA QUBO)
"""
import time
from typing import Any, Dict, List
import numpy as np

from .classical_baselines import pulp_milp_knapsack
from .knapsack_solver import solve_quantum_knapsack
from .qaoa_solver import solve_qubo_with_qaoa


def run_quantum_multi_dept_allocation(
    dept_requests: List[Dict[str, Any]],
    total_budget: float,
    shots: int = 512,
) -> Dict[str, Any]:
    """
    Allocates limited municipal budget across multi-department civic mitigation requests
    using slack-variable QUBO + QAOA on AerSimulator, compared against PuLP MILP.
    """
    t0 = time.perf_counter()
    items = [
        {
            "id": r["id"],
            "label": f"{r['department_code']}: {r['label']}",
            "department_code": r["department_code"],
            "value": float(r["priority_score"]) + (20.0 if r.get("is_joint") else 0.0),
            "weight": max(1.0, float(r.get("estimated_cost", 5000.0)) / 1000.0),
        }
        for r in dept_requests[:8]
    ]
    budget_k = max(10, int(round(total_budget / 1000.0)))
    res = solve_quantum_knapsack(items=items, capacity=budget_k, shots=shots)
    qaoa = res["qaoa"]
    milp = pulp_milp_knapsack([it["value"] for it in items], [it["weight"] for it in items], float(budget_k))

    return {
        "job_type": "quantum_multi_dept_allocation",
        "solver_used": qaoa["solver_used"],
        "fallback_triggered": not res["is_feasible"],
        "fallback_reason": None if res["is_feasible"] else "Capacity repaired via MILP",
        "qubit_count": qaoa["qubit_count"],
        "circuit_depth": qaoa["circuit_depth"],
        "shots": qaoa["shots"],
        "optimizer_iterations": qaoa["optimizer_iterations"],
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "objective_value": res["quantum_total_value"],
        "classical_baseline_value": milp["total_value"],
        "optimality_gap_pct": res["optimality_gap_pct"],
        "is_feasible": res["is_feasible"],
        "qubo_matrix": res["qubo_matrix"],
        "ising_hamiltonian": qaoa["ising_hamiltonian"],
        "circuit_summary": {
            "gate_counts": qaoa["gate_counts"],
            "circuit_text": qaoa["circuit_text"],
            "optimal_params": qaoa["optimal_params"],
        },
        "measurement_distribution": qaoa["measurement_distribution"],
        "convergence_trace": qaoa["convergence_trace"],
        "classical_comparison": {"pulp_milp": milp, "exact_dp": res["classical_baseline"]},
        "solution_decoded": {
            "selected_allocations": res["selected_items"],
            "budget_used_k": res["quantum_total_weight"],
            "budget_limit_k": budget_k,
        },
    }


def run_quantum_emergency_routing(
    hazards: List[Dict[str, Any]],
    max_dispatch: int = 3,
    shots: int = 512,
) -> Dict[str, Any]:
    """
    Solves a QAOA Cardinality-Constrained Critical Hazard Prioritization QUBO:
    Selects the exact top K emergency hazards minimizing SLA delay + spatial spread penalty.
    """
    t0 = time.perf_counter()
    sub = hazards[:6]
    n = len(sub)
    k = min(max_dispatch, n)
    Q = np.zeros((n, n), dtype=np.float64)
    P_card = 150.0

    # Linear terms: maximize severity + waiting_hours urgency; Quadratic: reward nearby pairs for rapid chained response
    for i in range(n):
        urg = float(sub[i].get("priority_score", 70.0)) + float(sub[i].get("waiting_hours", 1.0)) * 3.0
        Q[i, i] -= urg
        # Cardinality penalty P * (sum x_i - k)^2
        Q[i, i] += P_card * (1.0 - 2.0 * k)
        for j in range(i + 1, n):
            dist = ((sub[i]["lat"] - sub[j]["lat"]) ** 2 + (sub[i]["lng"] - sub[j]["lng"]) ** 2) ** 0.5 * 111.0
            Q[i, j] += P_card + dist * 4.0
            Q[j, i] += P_card + dist * 4.0

    def feasibility_fn(bs: str) -> bool:
        return bs.count("1") == k

    qaoa_res = solve_qubo_with_qaoa(Q=Q, feasibility_fn=feasibility_fn, p_layers=2, shots=shots, max_iter=26)
    bs = qaoa_res["best_bitstring"] or ("1" * k + "0" * (n - k))
    selected = [sub[i] for i in range(n) if bs[i] == "1"]
    if len(selected) != k:
        selected = sorted(sub, key=lambda h: float(h.get("priority_score", 0.0)), reverse=True)[:k]

    greedy = sorted(sub, key=lambda h: float(h.get("priority_score", 0.0)), reverse=True)[:k]
    q_score = sum(float(h.get("priority_score", 0.0)) for h in selected)
    g_score = sum(float(h.get("priority_score", 0.0)) for h in greedy)

    return {
        "job_type": "quantum_emergency_routing",
        "solver_used": qaoa_res["solver_used"],
        "fallback_triggered": not qaoa_res["is_feasible"],
        "fallback_reason": None if qaoa_res["is_feasible"] else "Cardinality repaired to top K hazards",
        "qubit_count": qaoa_res["qubit_count"],
        "circuit_depth": qaoa_res["circuit_depth"],
        "shots": qaoa_res["shots"],
        "optimizer_iterations": qaoa_res["optimizer_iterations"],
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "objective_value": round(q_score, 2),
        "classical_baseline_value": round(g_score, 2),
        "optimality_gap_pct": round(max(0.0, (g_score - q_score) / max(1.0, g_score)) * 100.0, 2),
        "is_feasible": qaoa_res["is_feasible"],
        "qubo_matrix": np.round(Q, 2).tolist(),
        "ising_hamiltonian": qaoa_res["ising_hamiltonian"],
        "circuit_summary": {
            "gate_counts": qaoa_res["gate_counts"],
            "circuit_text": qaoa_res["circuit_text"],
            "optimal_params": qaoa_res["optimal_params"],
        },
        "measurement_distribution": qaoa_res["measurement_distribution"],
        "convergence_trace": qaoa_res["convergence_trace"],
        "classical_comparison": {"greedy_urgency_score": round(g_score, 2)},
        "solution_decoded": {"emergency_dispatch_queue": selected, "dispatch_count": k},
    }
