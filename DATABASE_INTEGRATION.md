# Q-Civic — MongoDB Database Integration & Persistence Architecture

## 1. Native MongoDB Backend (`pymongo` + MongoDB 8.0)

Q-Civic persists all application and user data in **MongoDB** ([backend/app/database.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app/database.py), [backend/app/mongo_odm.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app/mongo_odm.py)), configured via [backend/app/config.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app/config.py):

- **Local Development**: `MONGODB_URI=mongodb://127.0.0.1:27017`, `MONGODB_DB_NAME=qcivic_db`
- **Production Docker Stack**: [docker-compose.yml](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/docker-compose.yml) runs official `mongo:8.0` with persistent `mongodata:/data/db` storage (`MONGODB_URI=mongodb://mongo:27017`).
- **Auto-Increment Sequences & Indexes**: The `_counters` collection maintains atomic sequential integer IDs per collection, while `ensure_mongo_indexes()` creates unique and query indexes across all 22 collections on startup ([backend/app/main.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app/main.py)).

---

## 2. Core MongoDB Collections ([backend/app/models.py](file:///c:/Users/latesh/OneDrive/Desktop/q-civic/backend/app/models.py))

| Category | MongoDB Collections | Stored Documents |
| :--- | :--- | :--- |
| **User & Auth** | `users`, `otp_codes`, `refresh_tokens` | Account name, email, mobile, role (`citizen`, `department_admin`, `inspection_officer`, `field_worker`, `super_admin`), language (`en`/`te`/`hi`), verification & approval flags, OTP codes with expiration, JWT refresh tokens |
| **Organization & GIS** | `departments`, `wards` | 6 municipal departments (SLA hours, allocated & used budgets), municipal ward polygons (`boundary_polygon`), centroids, population & zones |
| **Fleet & Field Workforce** | `workers`, `vehicles`, `equipment` | Registered staff & drivers linked to `users`, live spotted map coordinates (`current_lat`, `current_lng`), availability, daily hours, vehicle capacities, fuel efficiency, cost/km, equipment stock |
| **Q-Waste IoT** | `waste_bins`, `sensor_telemetry` | Smart bin locations, waste category, sensitive-site flag, fill %, weight (kg), ESP32 ultrasonic distance & battery telemetry documents |
| **Civic Issue Lifecycle** | `complaints`, `complaint_images`, `verification_results`, `severity_assessments`, `mitigation_plans`, `feedback` | Tracking codes, GPS coordinates, street/city metadata, SHA-256 & perceptual dHash hashes, EXIF metadata, QML vs Classical verification labels, 0–100 severity breakdown, mitigation checklists, completion photos, citizen feedback & appeals |
| **Dispatch & Quantum Engine** | `assignments`, `routes`, `quantum_jobs` | Worker & vehicle assignments (including nearby cross-sector claims), road-network polylines/distances/ETAs/fuel costs, and complete quantum execution logs (QUBO matrices, Ising Hamiltonians, qubit counts, circuit depths, shots, measurement distributions, classical baselines) |
| **Notifications & Audit** | `notifications`, `email_dispatch_logs`, `audit_logs` | In-app alerts, SMTP return email audit logs (`smtp_sent` / `dev_outbox_recorded`), and immutable actor-entity decision audit trails |

---

## 3. Live MongoDB Inspection in the Application

Super Administrators can inspect real-time MongoDB collection counts and records directly in the UI:
* **Super Admin Command Center (`/admin`)** -> **Integrated Database Storage & Live Records** panel (`Engine: mongodb (qcivic_db)`)
* **Backend API Endpoint**: `GET /api/v1/admin/database-summary` returns active MongoDB database name, live `count_documents` totals across 11 core collections, and sanitized live document previews.
