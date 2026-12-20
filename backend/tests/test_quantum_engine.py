import numpy as np

from quantum_engine.qubo import evaluate_qubo, ising_energy, qubo_to_ising
from quantum_engine.qaoa_solver import solve_qubo_with_qaoa
from quantum_engine.knapsack_solver import solve_quantum_knapsack
from quantum_engine.qml_classifier import qml_verifier
from quantum_engine.service import (
    run_graph_partition_experiment,
    run_qaoa_vehicle_routing_and_assignment,
    run_worker_scheduling_experiment,
)
from tests.conftest import auth_header


def test_qubo_to_ising_exact_equivalence():
    Q = np.array([[2.0, -1.5, 0.5], [-1.5, 3.0, -2.0], [0.5, -2.0, 1.0]])
    ising = qubo_to_ising(Q)
    for bs in ("000", "001", "010", "011", "100", "101", "110", "111"):
        e_qubo = evaluate_qubo(Q, bs)
        e_ising = ising_energy(ising, bs)
        assert abs(e_qubo - e_ising) < 1e-4


def test_real_qiskit_qaoa_execution():
    Q = np.array([[-3.0, 1.0, 1.0], [1.0, -2.0, 1.0], [1.0, 1.0, -1.0]])
    res = solve_qubo_with_qaoa(Q, p_layers=1, shots=256, max_iter=15)
    assert res["solver_used"] == "qiskit_aer_qaoa"
    assert res["qubit_count"] == 3
    assert res["circuit_depth"] > 0
    assert len(res["measurement_distribution"]) > 0
    assert len(res["convergence_trace"]) > 0


def test_quantum_knapsack_respects_capacity():
    items = [
        {"id": 1, "value": 90.0, "weight": 40.0},
        {"id": 2, "value": 70.0, "weight": 35.0},
        {"id": 3, "value": 60.0, "weight": 50.0},
    ]
    res = solve_quantum_knapsack(items, capacity=80, shots=256)
    assert res["quantum_total_weight"] <= 80
    assert res["is_feasible"] is True


def test_qml_qsvc_vs_classical_benchmark():
    metrics = qml_verifier.train_and_benchmark()
    assert metrics["pca_qubits"] == 4
    assert "qsvc" in metrics and "classical_svm" in metrics and "classical_cnn_mlp" in metrics
    assert 0.0 <= metrics["qsvc"]["f1_score"] <= 1.0
    assert 0.0 <= metrics["qsvc"]["false_positive_rate"] <= 1.0


def test_quantum_api_and_simulated_failure_fallback(client):
    admin_hdr = auth_header(client, "superadmin@qcivic.gov")

    # 1. Real QAOA routing via API
    r_qaoa = client.post(
        "/api/v1/quantum/optimize",
        headers=admin_hdr,
        json={"problem_type": "qaoa_routing", "department_code": "sanitation", "shots": 256},
    )
    assert r_qaoa.status_code == 200, r_qaoa.text
    j1 = r_qaoa.json()
    assert j1["is_feasible"] is True
    assert j1["qubit_count"] >= 2

    # 2. Quantum solver failure triggers validated classical fallback
    r_fail = client.post(
        "/api/v1/quantum/optimize",
        headers=admin_hdr,
        json={"problem_type": "quantum_knapsack", "department_code": "roads", "simulate_failure": True},
    )
    assert r_fail.status_code == 200, r_fail.text
    j2 = r_fail.json()
    assert j2["fallback_triggered"] is True
    assert "fallback" in j2["solver_used"]
    assert j2["is_feasible"] is True

    # 3. QML benchmark endpoint
    r_qml = client.post(
        "/api/v1/quantum/optimize",
        headers=admin_hdr,
        json={"problem_type": "qml_classification"},
    )
    assert r_qml.status_code == 200, r_qml.text
    assert r_qml.json()["solver_used"] == "qiskit_zzfeaturemap_qsvc"
    assert r_qml.json()["objective_value"] >= 0.65

    # 4. Trotterized Quantum Annealing Crew Scheduling (runs real Qiskit Aer circuit!)
    r_ann = client.post(
        "/api/v1/quantum/optimize",
        headers=admin_hdr,
        json={"problem_type": "quantum_annealing", "department_code": "roads", "shots": 256},
    )
    assert r_ann.status_code == 200, r_ann.text
    assert r_ann.json()["solver_used"] == "qiskit_aer_trotterized_quantum_annealing"
    assert r_ann.json()["circuit_depth"] > 0

    # 5. Quantum Multi-Department Joint Budget Allocation
    r_multi = client.post(
        "/api/v1/quantum/optimize",
        headers=admin_hdr,
        json={"problem_type": "quantum_multi_dept_allocation", "budget_limit": 25000.0, "shots": 256},
    )
    assert r_multi.status_code == 200, r_multi.text
    assert r_multi.json()["solver_used"] == "qiskit_aer_qaoa"
    assert r_multi.json()["is_feasible"] is True

    # 6. Quantum Critical Hazard Emergency Prioritization
    r_emg = client.post(
        "/api/v1/quantum/optimize",
        headers=admin_hdr,
        json={"problem_type": "quantum_emergency_routing", "department_code": "roads", "shots": 256},
    )
    assert r_emg.status_code == 200, r_emg.text
    assert r_emg.json()["solver_used"] == "qiskit_aer_qaoa"

    # 7. Interactive QML sample verifier endpoint
    r_samp = client.post(
        "/api/v1/quantum/qml-verify-sample",
        headers=admin_hdr,
        json={"quality_score": 0.9, "manipulation_score": 0.05, "location_consistency": 0.95, "is_duplicate": False, "text_confidence": 0.9},
    )
    assert r_samp.status_code == 200, r_samp.text
    assert "qml_label" in r_samp.json()
