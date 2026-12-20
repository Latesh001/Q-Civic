"""QUBO formulation, Ising Hamiltonian conversion, and constraint validation utilities."""
from typing import Any, Callable, Dict, List, Tuple
import numpy as np


def evaluate_qubo(Q: np.ndarray, bitstring: str) -> float:
    """Evaluates x^T Q x for a binary string (qubit 0 is leftmost index)."""
    x = np.array([int(b) for b in bitstring], dtype=np.float64)
    return float(x @ Q @ x)


def qubo_to_ising(Q: np.ndarray) -> Dict[str, Any]:
    """
    Converts QUBO min x^T Q x (x in {0, 1}^n) to Ising Hamiltonian:
        H = offset + sum_i h_i Z_i + sum_{i<j} J_{ij} Z_i Z_j
    using x_i = (1 - Z_i) / 2.
    """
    n = Q.shape[0]
    Q_sym = 0.5 * (Q + Q.T)
    h = np.zeros(n, dtype=np.float64)
    J: Dict[Tuple[int, int], float] = {}
    offset = 0.0

    for i in range(n):
        offset += 0.5 * Q_sym[i, i]
        h[i] -= 0.5 * Q_sym[i, i]

    for i in range(n):
        for j in range(i + 1, n):
            q_ij = Q_sym[i, j] + Q_sym[j, i]  # 2 * Q_sym[i, j]
            if abs(q_ij) < 1e-12:
                continue
            offset += 0.25 * q_ij
            h[i] -= 0.25 * q_ij
            h[j] -= 0.25 * q_ij
            J[(i, j)] = 0.25 * q_ij

    return {
        "n_qubits": n,
        "offset": round(float(offset), 6),
        "linear_h": [round(float(v), 6) for v in h],
        "quadratic_J": [
            {"i": i, "j": j, "weight": round(float(w), 6)}
            for (i, j), w in J.items()
            if abs(w) > 1e-9
        ],
    }


def ising_energy(ising: Dict[str, Any], bitstring: str) -> float:
    """Computes Ising energy for spin z_i = 1 - 2 * x_i."""
    z = [1.0 - 2.0 * int(b) for b in bitstring]
    energy = float(ising["offset"])
    for idx, hi in enumerate(ising["linear_h"]):
        energy += hi * z[idx]
    for term in ising["quadratic_J"]:
        energy += term["weight"] * z[term["i"]] * z[term["j"]]
    return energy


def select_best_feasible_bitstring(
    counts: Dict[str, int],
    Q: np.ndarray,
    feasibility_fn: Callable[[str], bool],
) -> Tuple[str | None, float | None, bool]:
    """
    Scans measured bitstrings sorted by lowest QUBO energy; returns the best
    feasible bitstring if found, otherwise returns the best raw bitstring marked infeasible.
    """
    if not counts:
        return None, None, False
    candidates = sorted(counts.keys(), key=lambda bs: evaluate_qubo(Q, bs))
    for bs in candidates:
        if feasibility_fn(bs):
            return bs, evaluate_qubo(Q, bs), True
    best_raw = candidates[0]
    return best_raw, evaluate_qubo(Q, best_raw), False
