# Business Requirements Document (BRD) — Q-Civic

**Project Name**: Q-Civic: Quantum-Enabled Smart Civic Issue Resolution & Municipal Resource Optimization System  
**Version**: 1.0  
**Target Organizations**: Municipal Corporations, Urban Local Bodies (ULBs), Smart City SPVs, Towns, and Village Administrations

---

## 1. Executive Summary & Business Objective

Municipalities face chronic bottlenecks when resolving citizen complaints across roads, sanitation, drainage, water supply, animal welfare, and roadside horticulture: delayed grievance triage, duplicate or unverified submissions, inefficient manual vehicle dispatch, lack of cross-sector field coordination, and opaque communication with citizens.

**Q-Civic** solves these operational gaps by unifying:
1. **Citizen-first omnichannel grievance intake** (camera capture, voice/text intake in English, Telugu, and Hindi, and exact Leaflet/OpenStreetMap pin placement).
2. **AI + Quantum-assisted evidence screening & department auto-routing** to reduce false, duplicate, or misrouted tickets while keeping human officers in final decision authority.
3. **Real-time GIS & Dynamic Worker/Fleet Spotting** so nearby available workers across sectors can be dispatched or claim nearby open issues immediately using road-network routes.
4. **Live Qiskit Quantum Optimization & Q-Waste ESP32 IoT telemetry** to optimize routes, vehicle capacity, maintenance budgets, service zone partitioning, and crew scheduling alongside validated classical baselines.
5. **Closed-loop accountability** with automated SMTP return emails at every lifecycle milestone, citizen ratings, rejection appeals, and immutable MongoDB audit trails.

---

## 2. Business Goals & Success Metrics (KPIs)

| Business Goal | Operational Driver | Measurable Target / Capability |
| :--- | :--- | :--- |
| **Faster Issue Triage & Routing** | Eliminate manual sorting of incoming complaints across departments | Auto-route grievances across 6 departments (`roads`, `sanitation`, `drainage`, `water`, `animal_welfare`, `horticulture`) with multi-department joint routing and manual officer fallback when confidence `< 0.55` |
| **Immediate Life-Safety Escalation** | Prevent critical hazards from waiting in batch scheduling queues | Synchronous `Critical` (`Escalated`) bypass for main-road hazards, sewage flooding, suspected drinking water contamination, animal bite incidents, and electrical/collapsed trees |
| **Higher First-Contact Dispatch Speed** | Leverage closest available municipal personnel across sectors | Dynamic map spotting of workers & vehicles + cross-sector **"Take Responsibility"** nearby claiming sorted by road-network distance and ETA |
| **Resource & Fuel Efficiency** | Constrain dispatches to real truck weight capacity, shifts & budgets | Quantum Knapsack, QAOA Routing, Graph Partitioning, and Trotterized Quantum Annealing compared directly against Exact DP, PuLP MILP, Simulated Annealing, and Greedy baselines |
| **Citizen Transparency & Trust** | Eliminate "black-box" complaint status | Instant Gmail/SMTP return email + WebSocket/in-app alert on every status transition, before/after photo verification, feedback closure, and appeal workflow |
| **Clean, Audit-Ready Persistence** | Replace static mock data with verifiable persistent storage | 22 native MongoDB 8.0 collections (`qcivic_db`) with strict Role-Based Access Control (RBAC), immutable `audit_logs`, and zero dummy records in production startup |

---

## 3. Stakeholders & User Personas

| Persona / Role (`role`) | Dashboard Route | Primary Business Responsibilities |
| :--- | :--- | :--- |
| **Citizen (`citizen`)** | `/citizen` | Registers via passwordless Email OTP; captures/uploads issue photos; sets exact GPS or manual map pin; previews predicted sector & severity; tracks status; views anonymized nearby area issues; submits feedback ratings or rejection appeals. |
| **Department Administrator (`department_admin`)** | `/department` | Manages one of the 6 municipal sectors; registers real vehicles, workers, and Q-Waste smart bins; scatters/spots crew on the live map; verifies evidence; approves/modifies mitigation plans; updates statuses (`In Progress` / `Resolved`); dispatches own or cross-sector workers; triggers Quantum Optimization. |
| **Field Inspection Officer (`inspection_officer`)** | `/field`, `/department` | Conducts on-site verification; inspects exact-location complaint queues; overrides severity scores with mandatory audit reasons; requests additional citizen evidence; claims nearby open issues across any sector. |
| **Field Worker / Vehicle Driver (`field_worker`)** | `/field` | Views approved assignments & road-network navigation routes; spots/updates live coordinates on the map; claims nearby unclaimed open issues in any sector; starts work (`In Progress`); uploads completion photo (`Resolved`); clears Q-Waste bin fill levels upon collection. |
| **Municipal Super Administrator (`super_admin`)** | `/admin`, `/quantum` | City-wide executive oversight across KPIs, unresolved critical queues, department resolution charts, staff provisioning/approval, fleet/ward registration, audit log review, JSON report export, live MongoDB database inspection, and Quantum Research benchmarking. |

---

## 4. Functional Business Requirements

### BR-01: Passwordless Role-Based Onboarding & Access Control
* **Single-Step Email OTP Flow**: Users register with full name, email, mobile number, preferred language (`en`, `te`, `hi`), and role (`Citizen`, any of the 6 Department Admin sectors, `Inspection Officer`, `Field Worker / Driver`, or `Super Admin`) without mandatory password, city, or locality entry. Registration dispatches an OTP via SMTP email and redirects directly to Login for single-OTP verification.
* **Security & Isolation**: Access relies on signed JWT Access + Refresh tokens, per-IP sliding-window rate limiting, and strict RBAC isolating cross-department modification and cross-citizen private details (`citizen_id`, private contact details redacted in public nearby feeds).

### BR-02: Citizen Grievance Intake & Localization
* Supports **English, Telugu, and Hindi** localization alongside Web Speech voice-to-text input.
* Supports live device camera capture and existing photograph upload (`JPEG`, `PNG`, `WEBP`, up to `10 MB`).
* Captures GPS coordinates (only upon user interaction — **never background-tracked**) and supports manual click-to-correct Leaflet map placement, reverse-geocoded via OpenStreetMap Nominatim.
* Provides real-time **Area Snapshot** across all 6 municipal sectors strictly scoped to the user's selected coordinates or ward.

### BR-03: Classical + Quantum Evidence Screening & Auto-Routing
* Classical validation verifies MIME type/size, image quality score, SHA-256 exact hash duplicates, perceptual dHash Hamming-distance duplicates, EXIF metadata, blur/manipulation heuristics, and advisory GPS distance consistency.
* **Quantum ML Screening**: Encodes extracted features via 4D PCA + `ZZFeatureMap` into a Fidelity Quantum Kernel `QSVC` model alongside Classical SVM and MLP baselines, returning one of: `Likely genuine`, `Suspicious`, `Duplicate`, `Insufficient evidence`, or `Irrelevant`.
* Low classification confidence (`< 0.55`) automatically flags `needs_manual_routing=True` for officer triage.

### BR-04: Transparent Severity Scoring & Sector Modules
* Normalizes multi-factor risk into a **0–100 Priority Score** (`Low`: 0–39, `Medium`: 40–59, `High`: 60–79, `Critical`: 80–100), incorporating waiting-time SLA aging penalties.
* Sector-specific workflows across all **6 Municipal Departments**:
  1. **Roads & Civil Engineering**: Road category, lane position, pothole extent, traffic exposure, proximity to schools/hospitals, mitigation plans (materials, crew, cost, safety cones).
  2. **Sanitation & Waste (Q-Waste)**: ESP32 ultrasonic + load-cell MQTT bin telemetry (`fill_level_pct`, `current_weight_kg`, sensitive-site priority) and capacity-constrained quantum bin-to-MRF collection routing.
  3. **Drainage & Sewage**: Flood exposure, drinking-water proximity risk, jetting/suction dispatch.
  4. **Water Supply**: Pipeline leakage loss estimation, tanker allocation, mandatory immediate escalation for suspected contamination (never judged safe from photos alone).
  5. **Animal Welfare & Veterinary**: Humane animal rescue dispatch; medical attention guidance for bite incidents (never treats mere stray presence as dangerous).
  6. **Municipal Horticulture & Trees**: Distinguishes fallen trees, leaning hazards, footpath branches, road blockages, and immediate emergency escalation near electrical lines.

### BR-05: Dynamic Worker Spotting & Cross-Sector Nearby Claim
* Registered field staff and vehicles maintain live GPS coordinates (`current_lat`, `current_lng`) rendered on operational maps.
* Admins and responders can randomly spot/scatter available field units over an active area map (`POST /api/v1/departments/resources/spot-map`) to simulate or coordinate dynamic patrol coverage.
* Nearby available workers/officers can view unclaimed open issues across **all 6 sectors** sorted by road distance and ETA, and click **Take Responsibility** (`POST /api/v1/field/issues/{id}/claim`) to immediately generate a road-network route and resolve urgent nearby problems regardless of sector boundary.

### BR-06: Quantum Computing Engine & Honest Benchmarking
* Executes real **Qiskit Aer (`AerSimulator`)** circuits across 7 functional modes:
  1. **QAOA Vehicle Routing & Assignment** (`qaoa_routing`)
  2. **Quantum Knapsack** (`quantum_knapsack`)
  3. **Quantum Weighted Graph Partitioning** (`graph_partition`)
  4. **Trotterized Quantum Annealing / D-Wave Hook** (`quantum_annealing`)
  5. **QML Fidelity Kernel Evidence Verification** (`qml_classification`)
  6. **Multi-Department Joint Budget QAOA** (`quantum_multi_dept_allocation`)
  7. **Critical Hazard Emergency QAOA** (`quantum_emergency_routing`)
* Stores QUBO matrices, Ising Hamiltonians, qubit count, circuit depth, shots, measurement distributions, convergence traces, and classical baseline gaps in `quantum_jobs`. Falls back transparently to validated classical solvers (`fallback_triggered=True`) if constraints fail or quantum execution times out.

### BR-07: Complete Lifecycle & Automated Return Emails
* Tracks full complaint lifecycle: `Submitted` $\to$ `Under Review` $\to$ `Verified` $\to$ `Prioritized` $\to$ `Assigned` $\to$ `In Progress` (`Under Work`) $\to$ `Resolved` $\to$ `Closed`, plus `Rejected`, `Duplicate`, `Awaiting Evidence`, `Reopened`, and `Escalated`.
* Dispatches asynchronous SMTP return emails + in-app notifications at every state change and logs every delivery attempt in `email_dispatch_logs`.

---

## 5. Ethical, Privacy & Governance Guardrails

1. **Human Officer Authority**: Quantum ML and classical CV never auto-reject complaints or accuse citizens of fraud; authorized municipal officers make all final verification and rejection decisions.
2. **Non-Punitive GPS Handling**: A mismatch between a citizen's current GPS pin and the reported issue pin is logged only as a soft verification signal (supporting remote/delayed reporting).
3. **No Continuous Citizen Tracking**: Location access is strictly on-demand inside interactive submission/map views.
4. **Honest Quantum Reporting**: Both favorable and unfavorable experimental benchmarks against classical baselines are recorded and displayed without fabrication.

---

## 6. Non-Functional & Technical Requirements

* **Architecture Separation**: React + TypeScript + Vite + Tailwind + Leaflet + Recharts frontend ([frontend/src/](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/frontend/src)), FastAPI + PyMongo ODM backend ([backend/app/](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app)), and standalone Qiskit optimization library ([backend/quantum_engine/](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/quantum_engine)).
* **Database**: Native **MongoDB 8.0** (`qcivic_db`) storing 22 normalized document collections with indexed lookups and atomic sequence counters; clean startup initializes only the 6 core municipal departments without dummy data.
* **GIS & Telemetry**: Leaflet + OpenStreetMap tiles + OSRM/road-network distance routing + optional ESP32/MQTT broker integration.
* **Verification & Quality Gates**: Automated backend integration, RBAC isolation, quantum equivalence, GIS/IoT, and end-to-end lifecycle test suites (`pytest`), plus strict TypeScript production build checks (`tsc -b && vite build`).
