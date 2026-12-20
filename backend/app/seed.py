"""
Deterministic synthetic dataset seeder for Q-Civic:
  - 6 municipal departments
  - 6 municipal wards with polygon boundaries
  - 100 synthetic citizen accounts + demo accounts for all 5 roles
  - 30 synthetic workers (inspectors & field workers/drivers)
  - 10 synthetic municipal vehicles
  - 50 synthetic smart waste bins (Q-Waste)
  - 100 synthetic civic complaints across all 6 departments
All synthetic records are explicitly tagged with is_synthetic=True.
"""
import random
from datetime import datetime, timedelta, timezone

from .auth import hash_password
from .database import Session
from .models import (
    Assignment,
    Complaint,
    ComplaintStatus,
    Department,
    Equipment,
    MitigationPlan,
    Notification,
    SeverityAssessment,
    User,
    UserRole,
    Vehicle,
    VerificationLabel,
    VerificationResult,
    Ward,
    WasteBin,
    Worker,
)
from .services.severity_service import compute_severity_assessment
from .services.mitigation_service import generate_mitigation_plan


DEPARTMENTS_SPEC = [
    ("sanitation", "Sanitation & Waste Management", "Q-Waste smart collection, overflowing bins, illegal dumping & MRF routing", 12, 1200000.0),
    ("roads", "Roads & Civil Engineering", "Potholes, damaged asphalt, junction safety & road patching", 24, 2400000.0),
    ("drainage", "Drainage & Sewage Management", "Blocked storm drains, sewage overflow, desilting & flood mitigation", 12, 1500000.0),
    ("water", "Water Supply & Maintenance", "Pipeline leaks, water tankers, public taps & contamination testing", 8, 1800000.0),
    ("animal_welfare", "Animal Welfare & Veterinary Services", "Humane stray animal care, bite response & veterinary rescue", 6, 650000.0),
    ("horticulture", "Municipal Horticulture & Tree Maintenance", "Fallen trees, leaning hazards, footpath pruning & electrical clearance", 12, 800000.0),
]

WARDS_SPEC = [
    ("W-01", "Charminar Heritage Ward", "Hyderabad", "South Zone", 34000, 17.3616, 78.4747, [[17.350, 78.460], [17.350, 78.490], [17.375, 78.490], [17.375, 78.460]]),
    ("W-02", "Banjara Hills Ward", "Hyderabad", "West Zone", 41000, 17.4156, 78.4347, [[17.400, 78.415], [17.400, 78.455], [17.432, 78.455], [17.432, 78.415]]),
    ("W-03", "Secunderabad Junction Ward", "Hyderabad", "North Zone", 48000, 17.4399, 78.4983, [[17.425, 78.480], [17.425, 78.520], [17.458, 78.520], [17.458, 78.480]]),
    ("W-04", "Kukatpally Tech Ward", "Hyderabad", "North-West Zone", 56000, 17.4849, 78.4138, [[17.468, 78.395], [17.468, 78.435], [17.502, 78.435], [17.502, 78.395]]),
    ("W-05", "LB Nagar East Ward", "Hyderabad", "East Zone", 39000, 17.3457, 78.5522, [[17.330, 78.532], [17.330, 78.572], [17.365, 78.572], [17.365, 78.532]]),
    ("W-06", "Abids Central Ward", "Hyderabad", "Central Zone", 43000, 17.3910, 78.4762, [[17.376, 78.456], [17.376, 78.496], [17.405, 78.496], [17.405, 78.456]]),
]


def seed_database(db: Session, full_synthetic: bool = False) -> None:
    if db.query(Department).count() > 0:
        return

    rng = random.Random(2026)
    now = datetime.now(timezone.utc)
    default_pw_hash = hash_password("Qcivic@123")

    # 1. Core 6 Municipal Departments (always required as system taxonomy)
    depts: dict[str, Department] = {}
    for code, name, desc, sla, budget in DEPARTMENTS_SPEC:
        d = Department(
            code=code,
            name=name,
            description=desc,
            sla_hours=sla,
            budget_allocated=budget,
            budget_used=round(budget * rng.uniform(0.18, 0.42), 2) if full_synthetic else 0.0,
        )
        db.add(d)
        db.flush()
        depts[code] = d

    if not full_synthetic:
        db.commit()
        return

    # 2. Wards (only created in synthetic test mode)
    wards: list[Ward] = []
    for code, name, city, zone, pop, lat, lng, poly in WARDS_SPEC:
        w = Ward(code=code, name=name, city=city, zone=zone, population=pop, centroid_lat=lat, centroid_lng=lng, boundary_polygon=poly, is_synthetic=True)
        db.add(w)
        db.flush()
        wards.append(w)

    # 3. Core demo accounts for all 5 roles
    super_admin = User(
        full_name="Municipal Commissioner (Demo)",
        email="superadmin@qcivic.gov",
        mobile_number="9000000001",
        password_hash=default_pw_hash,
        role=UserRole.SUPER_ADMIN.value,
        city="Hyderabad",
        locality="GHMC HQ",
        is_verified=True,
        is_approved=True,
        is_synthetic=True,
    )
    db.add(super_admin)

    demo_citizen = User(
        full_name="Aarav Reddy (Demo Citizen)",
        email="citizen@qcivic.gov",
        mobile_number="9000000002",
        password_hash=default_pw_hash,
        role=UserRole.CITIZEN.value,
        city="Hyderabad",
        locality="Abids Central",
        is_verified=True,
        is_approved=True,
        is_synthetic=True,
    )
    db.add(demo_citizen)

    # 1 Department Admin, 1 Inspection Officer, 1 Field Worker per department (plus primary demo emails)
    dept_list = list(depts.values())
    for idx, dept in enumerate(dept_list):
        da = User(
            full_name=f"{dept.name.split('&')[0].strip()} Admin",
            email=f"admin.{dept.code}@qcivic.gov",
            mobile_number=f"90000001{idx:02d}",
            password_hash=default_pw_hash,
            role=UserRole.DEPARTMENT_ADMIN.value,
            department_id=dept.id,
            city="Hyderabad",
            locality=wards[idx % len(wards)].name,
            is_verified=True,
            is_approved=True,
            is_synthetic=True,
        )
        io_user = User(
            full_name=f"{dept.code.title()} Inspector {idx+1}",
            email=f"inspector.{dept.code}@qcivic.gov",
            mobile_number=f"90000002{idx:02d}",
            password_hash=default_pw_hash,
            role=UserRole.INSPECTION_OFFICER.value,
            department_id=dept.id,
            city="Hyderabad",
            locality=wards[idx % len(wards)].name,
            is_verified=True,
            is_approved=True,
            is_synthetic=True,
        )
        fw_user = User(
            full_name=f"{dept.code.title()} Field Crew {idx+1}",
            email=f"worker.{dept.code}@qcivic.gov",
            mobile_number=f"90000003{idx:02d}",
            password_hash=default_pw_hash,
            role=UserRole.FIELD_WORKER.value,
            department_id=dept.id,
            city="Hyderabad",
            locality=wards[idx % len(wards)].name,
            is_verified=True,
            is_approved=True,
            is_synthetic=True,
        )
        db.add_all([da, io_user, fw_user])
        db.flush()

        # Worker records linked to inspector & field crew
        w_insp = Worker(
            user_id=io_user.id,
            department_id=dept.id,
            ward_id=wards[idx % len(wards)].id,
            employee_code=f"INSP-{dept.code[:3].upper()}-{idx+1:02d}",
            name=io_user.full_name,
            role_title="inspector",
            skills=[dept.code, "inspection", "safety_audit"],
            shift="day",
            is_available=True,
            current_lat=wards[idx % len(wards)].centroid_lat,
            current_lng=wards[idx % len(wards)].centroid_lng,
            is_synthetic=True,
        )
        w_crew = Worker(
            user_id=fw_user.id,
            department_id=dept.id,
            ward_id=wards[idx % len(wards)].id,
            employee_code=f"CREW-{dept.code[:3].upper()}-{idx+1:02d}",
            name=fw_user.full_name,
            role_title="driver" if dept.code == "sanitation" else "technician",
            skills=[dept.code, "repair", "dispatch"],
            shift="day",
            is_available=True,
            current_lat=wards[idx % len(wards)].centroid_lat + 0.004,
            current_lng=wards[idx % len(wards)].centroid_lng - 0.003,
            is_synthetic=True,
        )
        db.add_all([w_insp, w_crew])

    db.flush()

    # 4. 100 synthetic citizen accounts (99 additional + demo_citizen = 100)
    citizens: list[User] = [demo_citizen]
    if full_synthetic:
        for c_idx in range(1, 100):
            ward = wards[c_idx % len(wards)]
            cz = User(
                full_name=f"Synthetic Citizen {c_idx:03d}",
                email=f"citizen{c_idx:03d}@synthetic.qcivic.local",
                mobile_number=f"910000{c_idx:04d}",
                password_hash=default_pw_hash,
                role=UserRole.CITIZEN.value,
                city="Hyderabad",
                locality=ward.name,
                preferred_language=rng.choice(["en", "en", "te", "hi"]),
                is_verified=True,
                is_approved=True,
                is_synthetic=True,
            )
            db.add(cz)
            citizens.append(cz)
        db.flush()

    # 5. Additional synthetic workers to reach 30 total workers (12 created above + 18 more = 30)
    existing_workers = db.query(Worker).all()
    if full_synthetic:
        shifts = ["morning", "day", "night"]
        for w_idx in range(18):
            dept = dept_list[w_idx % len(dept_list)]
            ward = wards[w_idx % len(wards)]
            wk = Worker(
                department_id=dept.id,
                ward_id=ward.id,
                employee_code=f"SYN-WRK-{w_idx+1:03d}",
                name=f"Field Specialist {w_idx+1:02d} ({dept.code})",
                role_title="driver" if w_idx % 3 == 0 else "technician",
                skills=[dept.code, "field_ops"],
                shift=shifts[w_idx % len(shifts)],
                is_available=(w_idx % 7 != 0),
                assigned_hours_today=round(rng.uniform(0.0, 4.5), 1),
                hourly_cost=round(rng.uniform(220.0, 380.0), 0),
                current_lat=ward.centroid_lat + rng.uniform(-0.012, 0.012),
                current_lng=ward.centroid_lng + rng.uniform(-0.012, 0.012),
                is_synthetic=True,
            )
            db.add(wk)
            existing_workers.append(wk)
        db.flush()

    # 6. 10 synthetic municipal vehicles
    vehicle_specs = [
        ("sanitation", "TS09-QC-1001", "compactor_truck", 3000.0, ["mixed", "organic", "recyclable"]),
        ("sanitation", "TS09-QC-1002", "compactor_truck", 2500.0, ["mixed", "organic"]),
        ("sanitation", "TS09-QC-1003", "hazmat_collector", 1500.0, ["hazardous", "recyclable", "mixed"]),
        ("roads", "TS09-QC-2001", "pothole_patcher", 2200.0, []),
        ("roads", "TS09-QC-2002", "asphalt_roller_van", 1800.0, []),
        ("drainage", "TS09-QC-3001", "jetting_suction", 2800.0, []),
        ("drainage", "TS09-QC-3002", "dewatering_pump_truck", 2000.0, []),
        ("water", "TS09-QC-4001", "water_tanker", 5000.0, []),
        ("animal_welfare", "TS09-QC-5001", "animal_ambulance", 800.0, []),
        ("horticulture", "TS09-QC-6001", "tree_crane", 2400.0, []),
    ]
    vehicles: list[Vehicle] = []
    for v_idx, (d_code, reg, v_type, cap, compat) in enumerate(vehicle_specs):
        ward = wards[v_idx % len(wards)]
        dept = depts[d_code]
        veh = Vehicle(
            department_id=dept.id,
            ward_id=ward.id,
            registration_no=reg,
            vehicle_type=v_type,
            capacity_kg=cap,
            remaining_capacity_kg=round(cap * rng.uniform(0.65, 1.0), 1),
            fuel_efficiency_km_per_l=round(rng.uniform(4.5, 9.0), 1),
            cost_per_km=round(rng.uniform(22.0, 38.0), 1),
            compatible_waste_types=compat,
            is_available=(v_idx != 6),
            current_lat=ward.centroid_lat + rng.uniform(-0.01, 0.01),
            current_lng=ward.centroid_lng + rng.uniform(-0.01, 0.01),
            is_synthetic=True,
        )
        db.add(veh)
        vehicles.append(veh)

    # Equipment per department
    for dept in dept_list:
        db.add(Equipment(department_id=dept.id, name=f"{dept.code.title()} Primary Response Kit", category=dept.code, total_units=8, available_units=6, unit_cost=750.0, is_synthetic=True))

    # 7. 50 synthetic smart waste bins (Q-Waste)
    if full_synthetic:
        sites = [None, "market", "school", "hospital", "dense_residential"]
        waste_cats = ["mixed", "organic", "recyclable", "hazardous"]
        for b_idx in range(1, 51):
            ward = wards[b_idx % len(wards)]
            fill = round(rng.uniform(20.0, 98.0), 1)
            cap = 250.0
            site = sites[b_idx % len(sites)]
            site_bonus = 20.0 if site in ("hospital", "school", "market") else (10.0 if site == "dense_residential" else 0.0)
            wb = WasteBin(
                bin_code=f"BIN-{b_idx:03d}",
                ward_id=ward.id,
                location_name=f"{ward.name} Point {b_idx}",
                latitude=round(ward.centroid_lat + rng.uniform(-0.012, 0.012), 6),
                longitude=round(ward.centroid_lng + rng.uniform(-0.012, 0.012), 6),
                capacity_kg=cap,
                fill_level_pct=fill,
                current_weight_kg=round(cap * (fill / 100.0), 1),
                waste_category=waste_cats[b_idx % len(waste_cats)],
                near_sensitive_site=site,
                collection_priority=round(min(100.0, fill * 0.8 + site_bonus), 1),
                last_collected_at=now - timedelta(hours=rng.randint(4, 72)),
                iot_device_id=f"ESP32-BIN-{b_idx:03d}",
                status="overflowing" if fill >= 85.0 else "normal",
                is_synthetic=True,
            )
            db.add(wb)

    # 8. 100 synthetic civic complaints across all 6 departments
    if full_synthetic:
        templates = [
            ("pothole", "roads", "Deep pothole on central traffic lane near junction", {"road_category": "main_road", "pothole_position": "central_lane", "damage_extent": "large"}),
            ("waste", "sanitation", "Overflowing community garbage bin near market", {"fill_level_pct": 92.0, "waste_category": "mixed", "near_sensitive_site": "market"}),
            ("drainage", "drainage", "Blocked storm drain causing stagnant sewage water", {"flooding_present": True, "near_drinking_water": False}),
            ("water", "water", "Main distribution pipeline leakage wasting drinking water", {"estimated_water_loss_lph": 450.0, "suspected_contamination": False}),
            ("animal_welfare", "animal_welfare", "Injured stray dog requiring veterinary assistance near school", {"injured_animal": True, "bite_incident": False, "near_sensitive_site": "school"}),
            ("tree", "horticulture", "Leaning roadside tree branch obstructing footpath and wire", {"tree_issue_type": "leaning_road", "near_electrical_line": True, "blocking_road": False}),
        ]
        statuses = [
            ComplaintStatus.SUBMITTED.value,
            ComplaintStatus.UNDER_REVIEW.value,
            ComplaintStatus.VERIFIED.value,
            ComplaintStatus.PRIORITIZED.value,
            ComplaintStatus.ASSIGNED.value,
            ComplaintStatus.IN_PROGRESS.value,
            ComplaintStatus.RESOLVED.value,
            ComplaintStatus.CLOSED.value,
        ]
        for c_idx in range(1, 101):
            cat, d_code, base_title, meta = templates[c_idx % len(templates)]
            dept = depts[d_code]
            ward = wards[c_idx % len(wards)]
            cz = citizens[c_idx % len(citizens)]
            st = statuses[c_idx % len(statuses)]
            hours_wait = rng.uniform(1.0, 40.0)
            sev = compute_severity_assessment(cat, base_title, meta, hours_waiting=hours_wait)

            comp = Complaint(
                tracking_code=f"QC-2026-{c_idx:04d}",
                citizen_id=cz.id,
                department_id=dept.id,
                ward_id=ward.id,
                category=cat,
                title=f"[Synthetic] {base_title} (#{c_idx})",
                description=f"Synthetic civic report #{c_idx} in {ward.name} for {dept.name}.",
                language="en",
                latitude=round(ward.centroid_lat + rng.uniform(-0.012, 0.012), 6),
                longitude=round(ward.centroid_lng + rng.uniform(-0.012, 0.012), 6),
                location_accuracy_m=round(rng.uniform(5.0, 22.0), 1),
                city=ward.city,
                ward_name=ward.name,
                street_name=f"Road {(c_idx % 14) + 1}, {ward.name}",
                approximate_address=f"{ward.name}, {ward.city}",
                status=st,
                severity_level=sev["severity_level"],
                priority_score=sev["computed_score"],
                classification_confidence=round(rng.uniform(0.76, 0.96), 3),
                is_critical_hazard=sev["is_critical_hazard"],
                escalation_reason=sev["escalation_reason"],
                sla_deadline=now + timedelta(hours=dept.sla_hours),
                module_metadata=meta,
                is_synthetic=True,
                created_at=now - timedelta(hours=hours_wait),
                resolved_at=(now - timedelta(hours=1)) if st in (ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value) else None,
            )
            db.add(comp)
            db.flush()

            db.add(
                VerificationResult(
                    complaint_id=comp.id,
                    recommended_status=VerificationLabel.LIKELY_GENUINE.value,
                    confidence=0.88,
                    quality_score=0.84,
                    manipulation_score=0.06,
                    location_consistency_score=0.95,
                    detected_inconsistencies=[],
                    predicted_category=cat,
                    predicted_department_code=d_code,
                    qml_label=VerificationLabel.LIKELY_GENUINE.value,
                    qml_confidence=0.85,
                    officer_decision="approved" if st not in (ComplaintStatus.SUBMITTED.value, ComplaintStatus.UNDER_REVIEW.value) else None,
                )
            )
            db.add(
                SeverityAssessment(
                    complaint_id=comp.id,
                    public_safety_risk=sev["public_safety_risk"],
                    public_health_risk=sev["public_health_risk"],
                    affected_people_score=sev["affected_people_score"],
                    traffic_exposure=sev["traffic_exposure"],
                    environmental_impact=sev["environmental_impact"],
                    infrastructure_damage=sev["infrastructure_damage"],
                    waiting_time_penalty=sev["waiting_time_penalty"],
                    computed_score=sev["computed_score"],
                    severity_level=sev["severity_level"],
                    factor_breakdown=sev["factor_breakdown"],
                )
            )
            if st in (ComplaintStatus.VERIFIED.value, ComplaintStatus.PRIORITIZED.value, ComplaintStatus.ASSIGNED.value, ComplaintStatus.IN_PROGRESS.value):
                mp = generate_mitigation_plan(comp)
                db.add(MitigationPlan(complaint_id=comp.id, **mp, status="approved" if st in (ComplaintStatus.ASSIGNED.value, ComplaintStatus.IN_PROGRESS.value) else "proposed"))

    db.commit()
