# Q-Civic System Architecture

## 1. Modular Separation of Concerns

Q-Civic strictly separates **application business logic** (`backend/app/`) from the **independent quantum optimization & QML engine** (`backend/quantum_engine/`) and the **React TypeScript presentation layer** (`frontend/src/`).

```
frontend (React + Vite + Tailwind + Leaflet + Recharts)
    │ REST (/api/v1/*) + WebSocket (/ws/notifications)
    ▼
backend/app (FastAPI + PyMongo Document ODM + Pydantic + RBAC)
    ├── routers/     (auth, complaints, departments, field, admin, waste_iot, quantum, gis, simulation)
    ├── services/    (storage, gis_service, verification_service, severity_service, mitigation_service, mqtt_iot_service)
    ├── mongo_odm.py (Pure PyMongo session manager, atomic sequence IDs, lazy relations & query builder)
    └── models.py    (22 native MongoDB document collections in qcivic_db with unique & spatial indexes)
    │
    ▼ Python Service Boundary
backend/quantum_engine (Independent Quantum & Classical Baseline Library)
    ├── qubo.py                -> QUBO matrix evaluation & exact Ising Hamiltonian mapping (offset, h, J)
    ├── qaoa_solver.py         -> Parameterized Qiskit QuantumCircuit + AerSimulator + COBYLA
    ├── knapsack_solver.py     -> Slack-encoded QUBO knapsack + Exact DP baseline
    ├── graph_partition.py     -> Balanced service-zone Max-Cut QUBO + 2-opt classical baseline
    ├── annealing_solver.py    -> D-Wave Ocean / clearly labeled Classical Simulated Annealing
    ├── qml_classifier.py      -> Visual features -> PCA -> ZZFeatureMap fidelity kernel -> QSVC vs SVM/MLP
    ├── classical_baselines.py -> Exact enumeration, PuLP MILP, Greedy nearest-neighbor
    └── service.py             -> Problem decomposition + hard-constraint enforcement + validated fallback
```

## 2. Safeguards & Ethical AI/Quantum Constraints

1. **Human-in-the-Loop Decision Authority**: Quantum and AI verification modules only return advisory confidence, detected inconsistencies, and recommended review statuses. Final acceptance or rejection is strictly executed by an authorized departmental officer.
2. **Privacy & Fair Geolocation**: Citizens are never continuously tracked in the background. GPS mismatch between a citizen's current pin and the reported issue pin is treated solely as a soft consistency signal—never as proof of fraud.
3. **Safety-First Critical Escalation**: Critical potholes, severe sewage flooding, suspected drinking water contamination, animal bite incidents, and electrical/tree collapse hazards bypass optimization queues and escalate immediately.
4. **Honest Quantum Reporting**: Every `QuantumJob` record stores qubit count, circuit depth, shots, optimizer iterations, execution time, optimality gap against classical baselines, and explicitly marks `fallback_triggered=True` whenever a classical solver or Simulated Annealing executes.
