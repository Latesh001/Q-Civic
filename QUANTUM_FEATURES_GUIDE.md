# Q-Civic — Quantum Computing Features Guide

Q-Civic runs an independent Python quantum optimization and machine learning engine ([backend/quantum_engine/](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine)) built on **Qiskit**, **Qiskit Aer (`AerSimulator`)**, and **Qiskit Machine Learning** alongside D-Wave Ocean integration hooks and validated classical baselines. Every run is saved in the `quantum_jobs` table and inspectable in the **Department Hub** (`/department`) and **Quantum Research Dashboard** (`/quantum`).

> **Core Safeguard**: Q-Civic never fabricates quantum superiority or fake execution metrics. Every job logs exact qubit count, circuit depth, shot count, convergence trace, optimality gap against a classical baseline, and flags `fallback_triggered=True` if a classical solver had to repair or replace an infeasible quantum solution.

---

## 1. QAOA Vehicle Routing & Job Assignment (`qaoa_routing`)
* **Where used**: Road potholes, drainage jetting, water tankers, animal rescue ambulances, horticulture cranes, and Q-Waste collection routes.
* **Source code**: [qaoa_solver.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/qaoa_solver.py), [qubo.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/qubo.py), [service.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/service.py)
* **How it works step by step**:
  1. Converts active civic complaints and available municipal vehicles into a **QUBO (Quadratic Unconstrained Binary Optimization)** matrix $Q$ minimizing road-network travel distance, priority-weighted delay, and vehicle capacity violations.
  2. Maps $Q$ mathematically to an **Ising Hamiltonian** ($H_C = c_0 + \sum_i h_i Z_i + \sum_{i<j} J_{ij} Z_i Z_j$) with local fields $h_i$ and couplings $J_{ij}$.
  3. Builds a parameterized $p$-layer **QAOA `QuantumCircuit`** (`H` superposition $\to$ Cost unitary `RZ`/`RZZ` $\to$ Mixer `RX` $\to$ measurement on all qubits) executed on Qiskit `AerSimulator`.
  4. Tunes $(\gamma, \beta)$ angles classically with **COBYLA**, filters measured bitstrings through hard feasibility constraints, sequences each vehicle's stops via road-network polylines (OSRM / tortuosity factor), and compares against a Greedy / OR-style classical baseline.

---

## 2. Quantum Knapsack Optimization (`quantum_knapsack`)
* **Where used**: Selecting which waste bins a compactor truck collects within weight capacity, or selecting high-priority civic repair jobs within limited departmental budget/materials.
* **Source code**: [knapsack_solver.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/knapsack_solver.py)
* **How it works step by step**:
  1. Encodes each job or smart bin as a binary variable $x_i \in \{0, 1\}$ (1 = selected, 0 = skipped) with priority score $v_i$ and cost/weight $w_i$.
  2. Converts the inequality constraint $\sum_i w_i x_i \le C$ into an equality penalty using **binary slack variables** $s_k$:
     $$\min_{x, s} -\sum_i v_i x_i + P\left(\sum_i w_i x_i + \sum_k 2^k s_k - C\right)^2$$
  3. Scales weights cleanly to stay within qubit limits (`max_qubits`), executes QAOA on `AerSimulator`, validates strict capacity feasibility, and compares the result against an exact classical Dynamic Programming (`exact_knapsack_dp`) baseline.

---

## 3. Quantum Weighted Graph Partitioning (`graph_partition`)
* **Where used**: Dividing active complaints or smart waste bins into balanced municipal service zones to reduce cross-zone vehicle travel.
* **Source code**: [graph_partition.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/graph_partition.py)
* **How it works step by step**:
  1. Models complaints/bins as graph nodes and builds a proximity similarity edge matrix $w_{ij} = \frac{1}{\text{distance}_{ij} + 0.2}$.
  2. Formulates a **Min-Cut + Zone-Balance QUBO**: penalizes splitting nearby nodes into different zones ($\sum_{i<j} w_{ij}(x_i - x_j)^2$) while adding a balance penalty $P(\sum_i x_i - N/2)^2$ so neither zone becomes overloaded.
  3. Solves via QAOA on `AerSimulator` and benchmarks cut weight and zone balance against a classical Kernighan-Lin style 2-opt swap solver.

---

## 4. Trotterized Quantum Annealing for Crew & Vehicle Scheduling (`quantum_annealing`)
* **Where used**: Matching available field workers, shifts, hourly budgets, and complaint durations while avoiding overtime and minimizing travel delay.
* **Source code**: [annealing_solver.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/annealing_solver.py)
* **How it works step by step**:
  1. Constructs a binary assignment QUBO encoding job-to-worker pairings $x_{j,w} \in \{0, 1\}$, one-worker-per-job enforcement, worker remaining daily hours, hourly labor cost, and distance from the worker's live spotted map coordinates.
  2. **Execution Modes**:
     - If `DWAVE_API_TOKEN` is configured, submits the BQM to D-Wave Ocean quantum annealer hardware.
     - Otherwise (default live simulation), runs **Trotterized Quantum Annealing via QAOA (`qiskit_aer_trotterized_quantum_annealing`)** on `AerSimulator`, recording qubit count, circuit depth, shots, and measurement distribution without falling back to a mocked answer.
  3. Independently runs a **Classical Simulated Annealing (Neal)** baseline on the same BQM and reports both energies (`classical_simulated_annealing_energy`) side-by-side so quantum vs classical annealing are clearly distinguished.

---

## 5. Quantum Machine Learning Image Evidence Verification (`qml_classification`)
* **Where used**: Assisting complaint image authenticity & anomaly screening during complaint intake (`POST /api/v1/complaints`) and live interactive testing in the **Quantum Research Dashboard** (`POST /api/v1/quantum/qml-verify-sample`).
* **Source code**: [qml_classifier.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/qml_classifier.py)
* **How it works step by step**:
  1. **Classical Pre-Processing**: Extracts image quality, edge/manipulation score, perceptual duplicate flag, GPS location consistency, text classification confidence, and 16 visual descriptors.
  2. **Dimensionality Reduction**: Applies `StandardScaler` + **PCA (4 components)**, bounded via `np.tanh(pca * 0.5) * (pi / 2.2)` to avoid phase wraparound on the Bloch sphere.
  3. **Quantum Feature Encoding & Fidelity Kernel**: Encodes the 4D feature vector into a **4-qubit `ZZFeatureMap`** circuit (`reps=2`, linear entanglement) and evaluates exact quantum statevector fidelity overlaps $K(x, x') = |\langle \phi(x) | \phi(x') \rangle|^2$ using `FidelityQuantumKernel` / `Statevector` inner products.
  4. **Classification & Benchmarking**: Trains **Quantum Support Vector Classification (QSVC)** and compares precision, recall, F1-score, false-positive rate, and false-rejection rate directly against Classical RBF-SVM and CNN-style MLP classifiers. Exposes an 8×8 quantum kernel similarity heatmap (`quantum_kernel_matrix_sample`).
  5. **Human-in-the-Loop Safeguard**: QML returns an advisory status (`Likely genuine`, `Suspicious`, `Duplicate`, `Insufficient evidence`, `Irrelevant`) — final approval or rejection is always made by a human departmental officer.

---

## 6. Quantum Multi-Department Joint Budget Allocation (`quantum_multi_dept_allocation`)
* **Where used**: Cross-department coordination when complaints span multiple departments (e.g., flooded road affecting Roads + Drainage + Water) under a shared municipal budget.
* **Source code**: [advanced_solvers.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/advanced_solvers.py)
* **How it works step by step**:
  1. Aggregates top open complaints across all 6 departments, applying a $+20$ priority bonus to joint multi-department issues (`joint_department_ids`).
  2. Converts the shared budget constraint into a slack-variable QUBO and executes QAOA on `AerSimulator`.
  3. Compares budget efficiency and funded issue value directly against a **PuLP MILP** classical solver (`pulp_milp_knapsack`) and exact DP.

---

## 7. Quantum Critical Hazard Emergency Prioritization (`quantum_emergency_routing`)
* **Where used**: Prioritizing urgent dispatch among multiple high-priority or critical hazards when immediate crew capacity is capped at $K$ simultaneous emergency dispatches.
* **Source code**: [advanced_solvers.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine/advanced_solvers.py)
* **How it works step by step**:
  1. Constructs a **Cardinality-Constrained QUBO** selecting exactly $K$ hazards using penalty $P_{\text{card}}\left(\sum_i x_i - K\right)^2$, maximizing urgency weighted by severity score plus waiting-time SLA pressure (`priority + 3 * waiting_hours`), and rewarding nearby pairs that can be chained quickly.
  2. Solves on `AerSimulator` via QAOA and compares against exact greedy top-$K$ selection.
  *Note*: Individual critical life-safety hazards (electrical line trees, contaminated drinking water, severe sewage flooding, dog bites) still trigger immediate `Escalated` alerts synchronously without waiting for batch optimization.

---

## 8. Q-Waste IoT Integrated Quantum Dispatch (`/api/v1/waste-iot/dispatch-quantum`)
* **Where used**: Sanitation & Waste Management Dashboard (`/department` -> **Sanitation**).
* **Source code**: [waste_iot.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app/routers/waste_iot.py)
* **How it works step by step**:
  1. Reads real-time ESP32 ultrasonic & load-cell telemetry bins (`fill_level_pct >= 60%`) and selects an eligible available compactor vehicle based on remaining capacity and travel cost.
  2. Runs **Quantum Knapsack** to select the highest-priority bins whose total weight does not exceed vehicle capacity.
  3. Runs **QAOA Routing** to sequence the route from the vehicle's live GPS $\to$ selected overflowing bins $\to$ nearest disposal/MRF recycling facility using road-network distances, and dispatches the assignment to the driver's `/field` dashboard.
