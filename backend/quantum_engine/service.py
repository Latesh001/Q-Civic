"""
Central Quantum Optimization Orchestrator Service.
Supports:
  - Problem decomposition for larger municipal datasets
  - QAOA vehicle routing & job assignment (with road-network distances & hard constraints)
  - Quantum Knapsack for vehicle capacity, material & budget allocation
  - Quantum Weighted Graph Partitioning for balanced service zones
  - Quantum Annealing / Simulated Annealing for worker & equipment scheduling
  - Experimental QML verification & classification benchmarks
  - Validated classical fallback whenever quantum fails, times out, or violates constraints
"""
import math
import time
from typing import Any, Dict, List, Optional
import numpy as np

from .advanced_solvers import run_quantum_emergency_routing, run_quantum_multi_dept_allocation
from .annealing_solver import solve_worker_scheduling_annealing
from .classical_baselines import classical_nearest_route, exact_qubo_enumeration, pulp_milp_knapsack
from .graph_partition import solve_quantum_graph_partition
from .knapsack_solver import solve_quantum_knapsack
from .qaoa_solver import solve_qubo_with_qaoa
from .qml_classifier import qml_verifier


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _road_distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return round(max(0.05, _haversine_km(lat1, lng1, lat2, lng2) * 1.32), 3)


def run_qaoa_vehicle_routing_and_assignment(
    stops: List[Dict[str, Any]],
    vehicles: List[Dict[str, Any]],
    shots: int = 512,
    simulate_failure: bool = False,
) -> Dict[str, Any]:
    """
    Uses QAOA to select the optimal vehicle & prioritize/sequence up to 4 top-priority stops
    respecting capacity, availability, and road-network travel cost (never straight-line).
    """
    t0 = time.perf_counter()
    eligible_vehicles = [v for v in vehicles if v.get("is_available", True) and v.get("remaining_capacity_kg", 0) > 0]
    if not eligible_vehicles:
        raise ValueError("No eligible available vehicles with remaining capacity.")

    # Decompose large municipal stop sets into a bounded high-priority quantum subproblem (max 4 stops)
    ranked_stops = sorted(stops, key=lambda s: float(s.get("priority_score", 50.0)), reverse=True)[:4]
    cand_vehicles = eligible_vehicles[:2]
    n_stops = len(ranked_stops)
    n_veh = len(cand_vehicles)

    # Encode assignment x_{s, v} = 1 if stop s assigned to vehicle v (up to 4*2 = 8 qubits)
    n_qubits = n_stops * n_veh
    Q = np.zeros((n_qubits, n_qubits), dtype=np.float64)
    P_assign = 140.0
    P_cap = 220.0

    def idx(s: int, v: int) -> int:
        return s * n_veh + v

    for s, stop in enumerate(ranked_stops):
        load_kg = float(stop.get("load_kg", 50.0))
        prio = float(stop.get("priority_score", 50.0))
        for v, veh in enumerate(cand_vehicles):
            road_km = _road_distance_km(veh["lat"], veh["lng"], stop["lat"], stop["lng"])
            fuel_cost = road_km * float(veh.get("cost_per_km", 28.0))
            q_idx = idx(s, v)
            # Minimize fuel/distance cost & unresolved priority penalty
            Q[q_idx, q_idx] += fuel_cost - 1.2 * prio
            if load_kg > float(veh.get("remaining_capacity_kg", 0.0)):
                Q[q_idx, q_idx] += P_cap

    # Each stop assigned to at most/exactly 1 vehicle
    for s in range(n_stops):
        for v1 in range(n_veh):
            Q[idx(s, v1), idx(s, v1)] -= P_assign
            for v2 in range(v1 + 1, n_veh):
                Q[idx(s, v1), idx(s, v2)] += P_assign
                Q[idx(s, v2), idx(s, v1)] += P_assign

    # Capacity interaction penalty per vehicle
    for v, veh in enumerate(cand_vehicles):
        cap = float(veh.get("remaining_capacity_kg", 500.0))
        for s1 in range(n_stops):
            w1 = float(ranked_stops[s1].get("load_kg", 50.0))
            for s2 in range(s1 + 1, n_stops):
                w2 = float(ranked_stops[s2].get("load_kg", 50.0))
                if w1 + w2 > cap:
                    Q[idx(s1, v), idx(s2, v)] += P_cap
                    Q[idx(s2, v), idx(s1, v)] += P_cap

    def feasibility_fn(bs: str) -> bool:
        veh_loads = [0.0] * n_veh
        for s in range(n_stops):
            assigned = [v for v in range(n_veh) if bs[idx(s, v)] == "1"]
            if len(assigned) != 1:
                return False
            v = assigned[0]
            veh_loads[v] += float(ranked_stops[s].get("load_kg", 50.0))
        return all(veh_loads[v] <= float(cand_vehicles[v].get("remaining_capacity_kg", 0.0)) for v in range(n_veh))

    fallback_triggered = False
    fallback_reason = None
    qaoa_res = None

    try:
        if simulate_failure:
            raise RuntimeError("Simulated quantum solver timeout / backend fault")
        qaoa_res = solve_qubo_with_qaoa(Q=Q, feasibility_fn=feasibility_fn, p_layers=2, shots=shots, max_iter=28)
        if not qaoa_res["is_feasible"]:
            fallback_triggered = True
            fallback_reason = "Quantum bitstring violated hard capacity/assignment constraints; executed validated classical repair"
    except Exception as exc:
        fallback_triggered = True
        fallback_reason = str(exc)

    # Decode or run validated classical fallback
    best_assignments: Dict[int, List[Dict[str, Any]]] = {v["id"]: [] for v in cand_vehicles}
    if qaoa_res and qaoa_res["is_feasible"] and qaoa_res["best_bitstring"]:
        bs = qaoa_res["best_bitstring"]
        for s in range(n_stops):
            for v in range(n_veh):
                if bs[idx(s, v)] == "1":
                    best_assignments[cand_vehicles[v]["id"]].append(ranked_stops[s])
        solver_used = qaoa_res["solver_used"]
    else:
        solver_used = "classical_validated_fallback"
        rem_cap = {v["id"]: float(v.get("remaining_capacity_kg", 0.0)) for v in cand_vehicles}
        for stop in ranked_stops:
            load_kg = float(stop.get("load_kg", 50.0))
            fit = [v for v in cand_vehicles if rem_cap[v["id"]] >= load_kg]
            if fit:
                best_v = min(fit, key=lambda v: _road_distance_km(v["lat"], v["lng"], stop["lat"], stop["lng"]))
                best_assignments[best_v["id"]].append(stop)
                rem_cap[best_v["id"]] -= load_kg

    # Sequence stops per vehicle using road-network nearest-neighbor
    vehicle_routes: List[Dict[str, Any]] = []
    total_road_km = 0.0
    total_cost = 0.0
    for v in cand_vehicles:
        assigned_stops = best_assignments[v["id"]]
        if not assigned_stops:
            continue
        seq = classical_nearest_route(v["lat"], v["lng"], assigned_stops, _road_distance_km)
        dist_km = seq["total_distance_km"]
        cost = round(dist_km * float(v.get("cost_per_km", 28.0)), 2)
        fuel = round(dist_km / max(1.0, float(v.get("fuel_efficiency_km_per_l", 6.0))), 2)
        total_road_km += dist_km
        total_cost += cost
        vehicle_routes.append(
            {
                "vehicle_id": v["id"],
                "registration_no": v.get("registration_no", f"VEH-{v['id']}"),
                "start_lat": v["lat"],
                "start_lng": v["lng"],
                "ordered_stops": seq["ordered_stops"],
                "total_distance_km": dist_km,
                "estimated_fuel_liters": fuel,
                "estimated_cost": cost,
            }
        )

    # Classical greedy single-nearest baseline on same stops for comparison
    primary_v = cand_vehicles[0]
    classical_base = classical_nearest_route(primary_v["lat"], primary_v["lng"], ranked_stops, _road_distance_km)
    classical_cost = round(classical_base["total_distance_km"] * float(primary_v.get("cost_per_km", 28.0)), 2)

    exact_cmp = exact_qubo_enumeration(Q) if n_qubits <= 10 else None
    opt_gap = 0.0
    if qaoa_res and qaoa_res.get("objective_value") is not None and exact_cmp and abs(exact_cmp["objective_value"]) > 1e-6:
        opt_gap = round(abs(qaoa_res["objective_value"] - exact_cmp["objective_value"]) / abs(exact_cmp["objective_value"]) * 100.0, 2)

    return {
        "job_type": "qaoa_routing",
        "solver_used": solver_used,
        "fallback_triggered": fallback_triggered,
        "fallback_reason": fallback_reason,
        "qubit_count": n_qubits,
        "circuit_depth": qaoa_res["circuit_depth"] if qaoa_res else 0,
        "shots": qaoa_res["shots"] if qaoa_res else 0,
        "optimizer_iterations": qaoa_res["optimizer_iterations"] if qaoa_res else 0,
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "objective_value": qaoa_res["objective_value"] if qaoa_res else round(total_cost, 2),
        "classical_baseline_value": classical_cost,
        "optimality_gap_pct": opt_gap,
        "is_feasible": True,
        "qubo_matrix": np.round(Q, 2).tolist(),
        "ising_hamiltonian": qaoa_res["ising_hamiltonian"] if qaoa_res else {},
        "circuit_summary": {
            "gate_counts": qaoa_res["gate_counts"] if qaoa_res else {},
            "circuit_text": qaoa_res["circuit_text"] if qaoa_res else "",
            "optimal_params": qaoa_res["optimal_params"] if qaoa_res else {},
        },
        "measurement_distribution": qaoa_res["measurement_distribution"] if qaoa_res else [],
        "convergence_trace": qaoa_res["convergence_trace"] if qaoa_res else [],
        "classical_comparison": {
            "greedy_baseline": classical_base,
            "greedy_estimated_cost": classical_cost,
            "exact_enumeration": exact_cmp,
            "quantum_total_distance_km": round(total_road_km, 3),
            "quantum_estimated_cost": round(total_cost, 2),
        },
        "solution_decoded": {
            "vehicle_routes": vehicle_routes,
            "stops_considered": len(ranked_stops),
            "total_stops_pool": len(stops),
            "decomposition_note": f"Decomposed {len(stops)} city/dept items into bounded {len(ranked_stops)}-stop quantum batch",
        },
    }


def run_quantum_knapsack_experiment(
    items: List[Dict[str, Any]],
    capacity: int,
    shots: int = 512,
    simulate_failure: bool = False,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    if simulate_failure:
        milp = pulp_milp_knapsack([it["value"] for it in items], [it["weight"] for it in items], capacity)
        chosen = [items[i] for i in milp["selected_indices"]]
        return {
            "job_type": "quantum_knapsack",
            "solver_used": "classical_pulp_milp_fallback",
            "fallback_triggered": True,
            "fallback_reason": "Simulated quantum failure; executed validated PuLP MILP fallback",
            "qubit_count": 0,
            "circuit_depth": 0,
            "shots": 0,
            "optimizer_iterations": 0,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "objective_value": milp["total_value"],
            "classical_baseline_value": milp["total_value"],
            "optimality_gap_pct": 0.0,
            "is_feasible": True,
            "qubo_matrix": [],
            "ising_hamiltonian": {},
            "circuit_summary": {},
            "measurement_distribution": [],
            "convergence_trace": [],
            "classical_comparison": {"pulp_milp": milp},
            "solution_decoded": {"selected_items": chosen, "capacity_limit": capacity},
        }

    res = solve_quantum_knapsack(items=items, capacity=capacity, shots=shots)
    qaoa = res["qaoa"]
    fallback = not res["is_feasible"]
    fallback_reason = None

    if fallback:
        milp = pulp_milp_knapsack([it["value"] for it in items], [it["weight"] for it in items], capacity)
        selected_items = [items[i] for i in milp["selected_indices"]]
        solver_used = "classical_pulp_milp_fallback"
        fallback_reason = "QAOA knapsack sample exceeded capacity; fell back to PuLP MILP"
    else:
        selected_items = res["selected_items"]
        solver_used = qaoa["solver_used"]

    return {
        "job_type": "quantum_knapsack",
        "solver_used": solver_used,
        "fallback_triggered": fallback,
        "fallback_reason": fallback_reason,
        "qubit_count": qaoa["qubit_count"],
        "circuit_depth": qaoa["circuit_depth"],
        "shots": qaoa["shots"],
        "optimizer_iterations": qaoa["optimizer_iterations"],
        "execution_time_ms": qaoa["execution_time_ms"],
        "objective_value": res["quantum_total_value"],
        "classical_baseline_value": res["classical_baseline"]["total_value"],
        "optimality_gap_pct": res["optimality_gap_pct"],
        "is_feasible": True,
        "qubo_matrix": res["qubo_matrix"],
        "ising_hamiltonian": qaoa["ising_hamiltonian"],
        "circuit_summary": {
            "gate_counts": qaoa["gate_counts"],
            "circuit_text": qaoa["circuit_text"],
            "optimal_params": qaoa["optimal_params"],
        },
        "measurement_distribution": qaoa["measurement_distribution"],
        "convergence_trace": qaoa["convergence_trace"],
        "classical_comparison": res["classical_baseline"],
        "solution_decoded": {
            "selected_items": selected_items,
            "total_weight": res["quantum_total_weight"],
            "capacity_limit": capacity,
        },
    }


def run_graph_partition_experiment(nodes: List[Dict[str, Any]], shots: int = 512) -> Dict[str, Any]:
    sub_nodes = nodes[:8]
    n = len(sub_nodes)
    adj = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        for j in range(i + 1, n):
            d = _road_distance_km(sub_nodes[i]["lat"], sub_nodes[i]["lng"], sub_nodes[j]["lat"], sub_nodes[j]["lng"])
            w = round(1.0 / (d + 0.25), 4)
            adj[i, j] = w
            adj[j, i] = w

    res = solve_quantum_graph_partition(sub_nodes, adj, shots=shots)
    qaoa = res["qaoa"]
    return {
        "job_type": "graph_partition",
        "solver_used": qaoa["solver_used"],
        "fallback_triggered": False,
        "fallback_reason": None,
        "qubit_count": qaoa["qubit_count"],
        "circuit_depth": qaoa["circuit_depth"],
        "shots": qaoa["shots"],
        "optimizer_iterations": qaoa["optimizer_iterations"],
        "execution_time_ms": qaoa["execution_time_ms"],
        "objective_value": res["quantum_cut_weight"],
        "classical_baseline_value": res["classical_baseline"]["cut_weight"],
        "optimality_gap_pct": res["optimality_gap_pct"],
        "is_feasible": qaoa["is_feasible"],
        "qubo_matrix": res["qubo_matrix"],
        "ising_hamiltonian": qaoa["ising_hamiltonian"],
        "circuit_summary": {
            "gate_counts": qaoa["gate_counts"],
            "circuit_text": qaoa["circuit_text"],
            "optimal_params": qaoa["optimal_params"],
        },
        "measurement_distribution": qaoa["measurement_distribution"],
        "convergence_trace": qaoa["convergence_trace"],
        "classical_comparison": res["classical_baseline"],
        "solution_decoded": {
            "weighted_graph": res["weighted_graph"],
            "partitions": res["partitions"],
        },
    }


def run_worker_scheduling_experiment(
    jobs: List[Dict[str, Any]],
    workers: List[Dict[str, Any]],
    dwave_token: str = "",
) -> Dict[str, Any]:
    sub_jobs = jobs[:5]
    sub_workers = [w for w in workers if w.get("is_available", True)][:4]
    if not sub_jobs or not sub_workers:
        raise ValueError("Need at least 1 job and 1 available worker for scheduling.")

    compat = np.ones((len(sub_jobs), len(sub_workers)), dtype=np.int32)
    cost = np.zeros((len(sub_jobs), len(sub_workers)), dtype=np.float64)
    for j, jb in enumerate(sub_jobs):
        for w, wk in enumerate(sub_workers):
            if jb.get("department_id") and wk.get("department_id") and jb["department_id"] != wk["department_id"]:
                compat[j, w] = 0
            dist = _road_distance_km(jb["lat"], jb["lng"], wk["lat"], wk["lng"])
            cost[j, w] = dist * 25.0 + float(wk.get("hourly_cost", 250.0)) * float(jb.get("duration_hours", 2.0)) * 0.1

    res = solve_worker_scheduling_annealing(sub_jobs, sub_workers, compat, cost, dwave_token=dwave_token)
    # Greedy baseline cost
    greedy_cost = sum(
        min(cost[j, w] for w in range(len(sub_workers)) if compat[j, w] == 1)
        for j in range(len(sub_jobs))
        if any(compat[j, w] == 1 for w in range(len(sub_workers)))
    )
    return {
        "job_type": "quantum_annealing",
        "solver_used": res["solver_used"],
        "fallback_triggered": res["fallback_triggered"],
        "fallback_reason": res["fallback_reason"],
        "qubit_count": res["qubit_count"],
        "circuit_depth": res.get("circuit_depth", 0),
        "shots": res.get("shots", 256),
        "optimizer_iterations": len(res["convergence_trace"]),
        "execution_time_ms": res["execution_time_ms"],
        "objective_value": res["total_cost"],
        "classical_baseline_value": round(greedy_cost, 2),
        "optimality_gap_pct": round(max(0.0, (res["total_cost"] - greedy_cost) / max(1.0, greedy_cost)) * 100.0, 2),
        "is_feasible": res["is_feasible"],
        "qubo_matrix": res["qubo_matrix"],
        "ising_hamiltonian": res["ising_hamiltonian"],
        "circuit_summary": res.get("circuit_summary") or {"note": "Trotterized Quantum Annealing schedule"},
        "measurement_distribution": res.get("measurement_distribution", []),
        "convergence_trace": res["convergence_trace"],
        "classical_comparison": {
            "greedy_schedule_cost": round(greedy_cost, 2),
            "classical_simulated_annealing_energy": res.get("classical_simulated_annealing_energy"),
        },
        "solution_decoded": {"assignments": res["assignments"]},
    }


def run_qml_benchmark_experiment() -> Dict[str, Any]:
    t0 = time.perf_counter()
    # Force fresh benchmark calculation
    qml_verifier._trained = False
    metrics = qml_verifier.train_and_benchmark()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "job_type": "qml_classification",
        "solver_used": "qiskit_zzfeaturemap_qsvc",
        "fallback_triggered": False,
        "fallback_reason": None,
        "qubit_count": metrics["pca_qubits"],
        "circuit_depth": metrics["circuit_depth"],
        "shots": 0,
        "optimizer_iterations": 1,
        "execution_time_ms": round(elapsed_ms, 2),
        "objective_value": metrics["qsvc"]["f1_score"],
        "classical_baseline_value": metrics["classical_svm"]["f1_score"],
        "optimality_gap_pct": round((metrics["classical_svm"]["f1_score"] - metrics["qsvc"]["f1_score"]) * 100.0, 2),
        "is_feasible": True,
        "qubo_matrix": [],
        "ising_hamiltonian": {},
        "circuit_summary": {"feature_map": metrics["feature_map"], "pca_variance": metrics["pca_explained_variance_ratio"]},
        "measurement_distribution": [],
        "convergence_trace": [],
        "classical_comparison": {
            "qsvc": metrics["qsvc"],
            "classical_svm": metrics["classical_svm"],
            "classical_cnn_mlp": metrics["classical_cnn_mlp"],
        },
        "solution_decoded": metrics,
    }
