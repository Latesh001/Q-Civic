"""Real Qiskit QAOA solver executed on Qiskit AerSimulator."""
import time
from typing import Any, Callable, Dict, List, Optional
import numpy as np
from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator
from scipy.optimize import minimize

from .qubo import evaluate_qubo, qubo_to_ising, select_best_feasible_bitstring


def build_qaoa_circuit(
    ising: Dict[str, Any],
    gammas: List[float],
    betas: List[float],
) -> QuantumCircuit:
    """Constructs a parameterized p-layer QAOA circuit from an Ising Hamiltonian."""
    n = ising["n_qubits"]
    qc = QuantumCircuit(n)
    qc.h(range(n))

    linear_h = ising["linear_h"]
    quad_j = ising["quadratic_J"]

    for gamma, beta in zip(gammas, betas):
        # Cost Hamiltonian unitary exp(-i * gamma * H_C)
        for i, h_i in enumerate(linear_h):
            if abs(h_i) > 1e-9:
                qc.rz(2.0 * float(gamma) * float(h_i), i)
        for term in quad_j:
            qc.rzz(2.0 * float(gamma) * float(term["weight"]), term["i"], term["j"])
        # Mixer Hamiltonian unitary exp(-i * beta * sum X_i)
        for i in range(n):
            qc.rx(2.0 * float(beta), i)

    qc.measure_all()
    return qc


def solve_qubo_with_qaoa(
    Q: np.ndarray,
    feasibility_fn: Optional[Callable[[str], bool]] = None,
    p_layers: int = 2,
    shots: int = 512,
    max_iter: int = 35,
    timeout_seconds: float = 12.0,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Solves a QUBO using Qiskit QAOA on AerSimulator with COBYLA classical tuning.
    Records qubit count, circuit depth, shots, iterations, convergence trace, and distribution.
    """
    start = time.perf_counter()
    n = Q.shape[0]
    if feasibility_fn is None:
        feasibility_fn = lambda _bs: True

    ising = qubo_to_ising(Q)
    backend = AerSimulator(seed_simulator=seed)
    convergence_trace: List[Dict[str, Any]] = []
    eval_counter = {"count": 0}
    last_counts: Dict[str, int] = {}

    def objective(params: np.ndarray) -> float:
        if (time.perf_counter() - start) > timeout_seconds:
            raise TimeoutError("QAOA optimization exceeded configured timeout")
        eval_counter["count"] += 1
        gammas = params[:p_layers].tolist()
        betas = params[p_layers:].tolist()
        qc = build_qaoa_circuit(ising, gammas, betas)
        job = backend.run(qc, shots=shots, seed_simulator=seed)
        raw_counts = job.result().get_counts()
        # Qiskit bitstrings are little-endian (rightmost bit = qubit 0); reverse to match QUBO index order
        norm_counts = {bs[::-1]: int(cnt) for bs, cnt in raw_counts.items()}
        last_counts.clear()
        last_counts.update(norm_counts)

        exp_val = sum(evaluate_qubo(Q, bs) * cnt for bs, cnt in norm_counts.items()) / max(1, sum(norm_counts.values()))
        convergence_trace.append({"iteration": eval_counter["count"], "expected_energy": round(float(exp_val), 4)})
        return float(exp_val)

    rng = np.random.default_rng(seed)
    init_params = rng.uniform(0.1, 1.2, size=2 * p_layers)

    res = minimize(
        objective,
        init_params,
        method="COBYLA",
        options={"maxiter": max_iter, "rhobeg": 0.4},
    )

    opt_gammas = res.x[:p_layers].tolist()
    opt_betas = res.x[p_layers:].tolist()
    final_qc = build_qaoa_circuit(ising, opt_gammas, opt_betas)
    final_job = backend.run(final_qc, shots=shots * 2, seed_simulator=seed)
    final_raw = final_job.result().get_counts()
    final_counts = {bs[::-1]: int(cnt) for bs, cnt in final_raw.items()}

    best_bs, best_obj, is_feasible = select_best_feasible_bitstring(final_counts, Q, feasibility_fn)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    top_dist = sorted(final_counts.items(), key=lambda x: x[1], reverse=True)[:12]
    total_shots = sum(final_counts.values()) or 1

    return {
        "solver_used": "qiskit_aer_qaoa",
        "qubit_count": n,
        "circuit_depth": int(final_qc.depth()),
        "gate_counts": {str(k): int(v) for k, v in final_qc.count_ops().items()},
        "p_layers": p_layers,
        "shots": shots * 2,
        "optimizer_iterations": eval_counter["count"],
        "execution_time_ms": round(elapsed_ms, 2),
        "best_bitstring": best_bs,
        "objective_value": round(float(best_obj), 4) if best_obj is not None else None,
        "is_feasible": is_feasible,
        "ising_hamiltonian": ising,
        "optimal_params": {"gammas": [round(float(g), 4) for g in opt_gammas], "betas": [round(float(b), 4) for b in opt_betas]},
        "measurement_distribution": [
            {
                "bitstring": bs,
                "count": cnt,
                "probability": round(cnt / total_shots, 4),
                "qubo_energy": round(evaluate_qubo(Q, bs), 4),
                "feasible": bool(feasibility_fn(bs)),
            }
            for bs, cnt in top_dist
        ],
        "convergence_trace": convergence_trace,
        "circuit_text": str(final_qc.draw(output="text", fold=100)),
    }
