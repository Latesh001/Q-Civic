# Q-Civic — End-to-End Application Flowchart & Feature Assignment

![Q-Civic End-to-End Flowchart](./Q-Civic%20Quantum%20Civic%20Resolution%20Flowchart.png)

---

## 1. Visual Diagram (Mermaid Flow)

```mermaid
flowchart TD
    A["1. START: Role-Based Registration (/register)<br/>• Citizen, 6 Dept Admins, Officer, Field Worker, Super Admin<br/>• Passwordless onboarding (Name, Email, Mobile, Role, Language)<br/>• Captures GPS pin for Field Workers & Officers<br/>• Generates 6-digit OTP via Gmail SMTP -> Persists User & Worker in DB"]
    --> B["2. Single-Step Email OTP Login & RBAC (/login)<br/>• Verifies OTP once (/auth/login-otp/verify)<br/>• Issues JWT Access + Refresh Tokens<br/>• Enforces strict Role-Based Access Control (RBAC)"]

    B -->|Citizen Role| C["3. Citizen Dashboard (/citizen)<br/>• English / Telugu / Hindi UI + Voice-to-Text + Camera Upload<br/>• Exact GPS OR Manual Leaflet Pin (no background tracking)<br/>• Area Snapshot across all 6 sectors<br/>• Live AI/QML Category & Severity Preview"]
    B -->|Dept Admin / Officer| F1["6A. Department Hub (/department)<br/>• 6 Sector Dashboards<br/>• Register Real Vehicles, Workers & Smart Bins<br/>• Spot Workers & Vehicles Randomly on Map<br/>• Update Status + Mitigation Plans + Citizen Email"]
    B -->|Field Worker / Officer| H["9. Field Operations (/field)<br/>• Nearby Open Issues Across ANY Sector<br/>• Take Responsibility Self-Claim + Road Polyline Route<br/>• Start Work & Upload Completion Photo"]
    B -->|Super Admin| F3["6C. Super Admin Command Center (/admin)<br/>• City KPIs, Unresolved Critical Queue & Charts<br/>• Provision Staff, Fleet & Wards + Spot Crew on Map<br/>• Live Database Storage Inspector (11 Core Tables)"]

    C -->|POST /api/v1/complaints| D["4. AI + Quantum Verification & GIS Engine<br/>• MIME/size check, SHA-256 & dHash perceptual duplicate detection<br/>• EXIF & soft GPS consistency + Manipulation score<br/>• Quantum ML (ZZFeatureMap Fidelity Kernel QSVC vs SVM/MLP)<br/>• GIS Ward Polygon / OSM Reverse Geocode + Multi-Dept Routing"]

    D --> E{"5. Severity Score (0-100) &<br/>Critical Hazard Safety Gate"}
    E -->|Score 80-100 or Critical Hazard| E1["IMMEDIATE ESCALATED BYPASS<br/>Critical potholes, sewage flood, contaminated drinking water,<br/>animal bites, electrical/collapsed trees -> Urgent Alert"]
    E -->|Low 0-39 / Medium 40-59 / High 60-79| F1

    E1 --> F1
    F1 <-->|Run Optimization| F2["6B. Quantum Computing Engine (/quantum)<br/>1. QAOA Vehicle Routing & Dispatch<br/>2. Quantum Knapsack (Capacity & Budget)<br/>3. Weighted Graph Partitioning (Service Zones)<br/>4. Trotterized Quantum Annealing (Crew Scheduling)<br/>5. Fidelity Quantum Kernel QSVC (Evidence Review)<br/>6. Multi-Dept Joint Budget QAOA<br/>7. Critical Hazard Emergency QAOA"]

    F1 -->|Sanitation Sector| G1["7. Q-Waste ESP32 IoT & Road GIS<br/>• Ultrasonic + Load-Cell Fill % Telemetry<br/>• Knapsack Bin Selection <= Vehicle Capacity<br/>• QAOA Road Route to MRF/Recycling Dropoff"]
    F1 -->|Spot & Assign Crew| G2["8. Spotted Workers & Cross-Sector Dispatch<br/>• Randomly spot workers/vehicles over the map<br/>• Assign own-sector OR nearby cross-sector worker<br/>• Compute OSRM / Road-Network Route + ETA"]
    F2 --> G1
    F2 --> G2

    G1 --> H
    G2 --> H

    H -->|Resolved + Photo + Return Email| I["10. Citizen Review, Feedback & Appeals<br/>• Instant SMTP Return Email + In-App Alert<br/>• 1-5 Star Rating closes issue (Closed)<br/>• Rejected/Duplicate appeals & extra evidence -> Reopened"]

    I --> J["11. END: Persistent MongoDB Database<br/>• MongoDB 8.0 (qcivic_db) via PyMongo ODM<br/>• 22 Collections: users, workers, vehicles, complaints,<br/>  assignments, quantum_jobs, routes, waste_bins,<br/>  email_dispatch_logs, notifications, audit_logs"]
    F3 --> J
```

---

## 2. Step-by-Step Text Flowchart (Start to End)

```text
[START]
   │
   ▼
[STEP 1] Role Registration (/register -> POST /api/v1/auth/register)
   ├─ Roles supported: Citizen, 6 Municipal Dept Admins, Field Inspection Officer,
   │  Field Worker / Driver, Municipal Super Admin
   ├─ Passwordless onboarding (Full Name, Email, Mobile, Role, Language)
   ├─ Captures operational GPS for Field Staff -> creates User + Worker record in DB
   └─ Issues 6-digit OTP via Gmail SMTP -> redirects to /login
   │
   ▼
[STEP 2] Single-Step Email OTP Login & RBAC (/login -> POST /api/v1/auth/login-otp/verify)
   ├─ Verifies 6-digit OTP once (eliminates double registration/login loops)
   ├─ Mints JWT Access + Refresh tokens, enforces Role-Based Access Control (RBAC)
   └─ Redirects user straight to role dashboard:
      ├─ citizen ──────────────► /citizen
      ├─ department_admin ─────► /department
      ├─ inspection_officer ───► /field  (+ /department access)
      ├─ field_worker ─────────► /field
      └─ super_admin ──────────► /admin  (+ /department, /field, /quantum access)
   │
   ▼
[STEP 3] Citizen Issue Reporting (/citizen)
   ├─ Features: Multilingual UI (English/Telugu/Hindi), Camera & File Upload,
   │  Voice-to-Text Description, Exact GPS + Manual Leaflet Pin Correction,
   │  Privacy Guarantee (no background GPS tracking), Live Sector Area Snapshot,
   │  Live Category & Severity Preview (/complaints/preview-classification)
   └─ Submits POST /api/v1/complaints
   │
   ▼
[STEP 4] AI + Quantum Verification & GIS Classification Pipeline
   ├─ Classical Image Pipeline: MIME/size checks, quality score, SHA-256 exact hash,
   │  dHash perceptual duplicate scan, EXIF & blur/manipulation score, soft GPS signal
   ├─ Quantum ML Pipeline: 16 visual cues -> PCA (4D) -> Qiskit ZZFeatureMap
   │  Fidelity Kernel -> QSVC recommendation vs Classical SVM & CNN-MLP
   ├─ Auto Department Routing: Assigns primary sector (Roads, Sanitation, Drainage,
   │  Water, Animal Welfare, Horticulture) + Joint Multi-Dept IDs + Manual fallback (<0.55)
   └─ GIS Ward & Address Resolution: Point-in-polygon Ward match + OSM Nominatim geocode
   │
   ▼
[STEP 5] Severity Scoring (0-100) & Critical Hazard Escalation Gate
   ├─ Weighted factors: Safety, Health, Population, Traffic, Environment, Damage, Wait Time
   ├─ Thresholds: Low (0-39) | Medium (40-59) | High (60-79) | Critical (80-100)
   └─ SAFETY-FIRST ESCALATION: Critical potholes, sewage flooding, suspected water
      contamination, bite incidents, electrical/collapsed trees bypass optimization -> ESCALATED
   │
   ▼
[STEP 6] Departmental Mitigation, Map Spotting & Quantum Optimization (/department & /quantum)
   ├─ Real Resource Registration: Add Vehicles, Workers & Q-Waste Smart Bins at exact pin
   ├─ Random Worker & Vehicle Spotting: POST /departments/resources/spot-map scatters
   │  responders randomly around operational area coordinates and persists them in DB
   ├─ Officer Verification & Status Controls: Approve / Reject / Request Evidence /
   │  Under Work (In Progress) / Resolved -> auto-dispatches SMTP Return Email to citizen
   ├─ Mitigation Plans: Auto-generates required materials, equipment, crew, cost, safety, route
   └─ Live Quantum Engine (7 Qiskit modules + Q-Waste Dispatch):
      QAOA Routing | Quantum Knapsack | Graph Partition | Trotterized Annealing |
      QML Evidence Kernel | Multi-Dept Joint Budget QAOA | Critical Emergency QAOA
   │
   ▼
[STEP 7] Nearby Cross-Sector Responsibility & Field Execution (/field)
   ├─ Nearby Open Issues Across ANY Sector: Field workers/officers see unclaimed open
   │  issues across all 6 sectors sorted by road distance & ETA from their spotted pin
   ├─ Self-Claim Responsibility: POST /field/issues/{id}/claim assigns nearest responder
   │  with turn-by-turn road polyline route, even across different departments
   ├─ Work Execution: Start Work (In Progress) -> Submit Completion Photo (Resolved)
   └─ If Sanitation Q-Waste bin assignment: marks bin emptied (5% fill, status="collected")
   │
   ▼
[STEP 8] Citizen Notification, Feedback, Appeals & Persistent DB Audit (/citizen & /admin)
   ├─ Every state transition sends an in-app alert, WebSocket ping, & Gmail SMTP Return Email
   ├─ Citizen rates 1-5 stars (/complaints/{id}/feedback) -> CLOSED
   ├─ Citizen can appeal Rejected/Duplicate complaints (/reconsider) or add photos -> REOPENED
   └─ All 22 collections persisted in MongoDB (qcivic_db); live inspection in Super Admin DB Inspector
[END]
```

---

## 3. Role & Feature Assignment Matrix

| Role | Entry Route | Core Assigned Features |
| :--- | :--- | :--- |
| **Citizen** | `/citizen` | Role registration (Email OTP), camera/photo complaint intake, voice & multilingual UI (`en`/`te`/`hi`), exact GPS + manual map pin, nearby issues across 6 sectors, live tracking, feedback rating, reconsideration & extra evidence upload, return email updates |
| **Department Administrator** | `/department` | Sector KPI & severity charts, vehicle/worker/smart-bin registration at exact GPS, random map spotting of workers/vehicles, officer verification & mitigation plan approval, status workflow (`Under Work`, `Resolved`, etc.), own or cross-sector crew assignment, all 7 quantum optimization runs, Q-Waste IoT dispatch |
| **Field Inspection Officer** | `/field`, `/department` | Inspection queue scoped to exact area, on-site photo verification & severity override with reasons, nearby cross-sector issue self-claim ("Take Responsibility"), spotted worker map pins, status & return email updates |
| **Field Worker / Vehicle Driver** | `/field` | Turn-by-turn road polyline navigation routes, approved task queue, vehicle remaining capacity & equipment checklist, "Spot Me Randomly on Map", cross-sector "Take Responsibility" claim for nearby open issues, completion photo upload, automatic Q-Waste bin empty sync |
| **Municipal Super Administrator** | `/admin`, `/quantum` | City-wide KPIs, unresolved critical list, live map with complaints + spotted workers + vehicles, staff provisioning & approval, ward/department/vehicle creation, audit logs, downloadable JSON reports, **Database Storage & Live Records Inspector**, full Quantum Research benchmarking |
