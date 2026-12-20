# Q-Civic: Quantum-Enabled Smart Civic Issue Resolution & Municipal Resource Optimization System

Q-Civic is a full-stack smart-city civic issue resolution and municipal operations platform integrating **Qiskit Quantum Optimization & Quantum Machine Learning**, **AI/Computer Vision Evidence Verification**, **Leaflet + OpenStreetMap + PostGIS + OSRM GIS Routing**, **ESP32/MQTT Q-Waste IoT Telemetry**, and **6 Municipal Department Workflows**.

## Key Capabilities

- **5 Role-Based Access Control (RBAC) Dashboards**:
  - Citizen Portal (Camera capture, GPS + manual map pin correction, voice description, English/Telugu/Hindi localization, live auto-classification, feedback & reconsideration)
  - Department Administrator Hub (6 departments: Sanitation/Q-Waste, Roads/Potholes, Drainage & Sewage, Water Supply, Animal Welfare, Municipal Horticulture/Trees)
  - Field Inspection Officer & Field Worker/Driver Operations (On-site checklists, road-network navigation routes, vehicle capacity tracking, completion evidence)
  - Municipal Super Administrator Command Center (Ward heatmaps, staff provisioning & approvals, City Simulation Mode, audit logs, downloadable reports)
  - Quantum Research Lab Dashboard (QUBO matrices, Ising Hamiltonians, Qiskit circuits, bitstring probability distributions, convergence traces, QSVC vs Classical SVM & CNN-MLP benchmarks)
- **Independent Python Quantum Engine** (`backend/quantum_engine/`):
  - **QAOA** (Qiskit Aer + COBYLA) for vehicle routing & job assignment
  - **Quantum Knapsack** with binary slack variables for vehicle capacity, repair materials & budget constraints
  - **Quantum Weighted Graph Partitioning** for balanced municipal service zones
  - **Annealing Crew Scheduling** (D-Wave Ocean when configured, with clearly labeled Classical Simulated Annealing & PuLP MILP baselines)
  - **Experimental QML Verification** (`ZZFeatureMap` fidelity kernel + QSVC vs Classical SVM & CNN-MLP)
  - **Validated Classical Fallbacks** whenever quantum solvers fail, time out, or return infeasible solutions

## Quick Start (Local Development)

### 1. Backend
```bash
cd backend
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
OpenAPI docs are available at `http://localhost:8000/docs`.

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Docker Compose (PostgreSQL + PostGIS + Mosquitto + Backend + Frontend)
```bash
cp .env.example .env
docker compose up --build
```

## Demo Credentials (Password: `Qcivic@123`)
- **Citizen**: `citizen@qcivic.gov`
- **Sanitation / Q-Waste Admin**: `admin.sanitation@qcivic.gov`
- **Roads Admin**: `admin.roads@qcivic.gov`
- **Inspection Officer**: `inspector.roads@qcivic.gov`
- **Field Worker / Driver**: `worker.sanitation@qcivic.gov`
- **Municipal Super Admin**: `superadmin@qcivic.gov`

## Running Tests
```bash
cd backend
pytest -v
```
