import random
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends

from ..auth import check_rate_limit, log_audit, require_roles
from ..database import Session, get_db
from ..models import Complaint, ComplaintStatus, Department, SeverityAssessment, User, UserRole, Vehicle, Ward, WasteBin, Worker
from ..schemas import SimulationStepRequest
from ..services.mqtt_iot_service import process_iot_telemetry
from ..services.severity_service import compute_severity_assessment

router = APIRouter(prefix="/simulation", tags=["City Simulation Mode"], dependencies=[Depends(check_rate_limit)])


@router.post("/step")
def run_simulation_step(
    payload: SimulationStepRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Simulates real-time municipal events:
      - New civic complaints across departments
      - Overflowing waste bins via ESP32 IoT telemetry
      - Vehicle movement updates
      - Random worker absences / shift changes
    All generated entities remain clearly marked is_synthetic=True.
    """
    rng = random.Random()
    now = datetime.now(timezone.utc)
    depts = db.query(Department).all()
    wards = db.query(Ward).all()
    citizen = db.query(User).filter(User.role == UserRole.CITIZEN.value).first()

    created_complaints = []
    templates = [
        ("pothole", "roads", "Simulated junction pothole after heavy rain", {"road_category": "main_road", "pothole_position": "central_lane", "damage_extent": "large", "flooded_or_rain": True}),
        ("waste", "sanitation", "Simulated market garbage accumulation", {"fill_level_pct": 94.0, "waste_category": "mixed", "near_sensitive_site": "market"}),
        ("drainage", "drainage", "Simulated overflowing storm drain", {"flooding_present": True, "near_drinking_water": False}),
        ("water", "water", "Simulated water main burst & pressure drop", {"estimated_water_loss_lph": 720.0, "suspected_contamination": False}),
        ("animal_welfare", "animal_welfare", "Simulated injured animal near residential street", {"injured_animal": True, "bite_incident": False}),
        ("tree", "horticulture", "Simulated fallen branch blocking footpath", {"tree_issue_type": "branch_footpath", "near_electrical_line": False}),
    ]
    dept_by_code = {d.code: d for d in depts}

    for _ in range(payload.new_complaints_count):
        if not citizen or not wards:
            break
        cat, d_code, title, meta = rng.choice(templates)
        dept = dept_by_code.get(d_code)
        ward = rng.choice(wards)
        sev = compute_severity_assessment(cat, title, meta)
        comp = Complaint(
            tracking_code=f"SIM-{uuid.uuid4().hex[:6].upper()}",
            citizen_id=citizen.id,
            department_id=dept.id if dept else None,
            ward_id=ward.id,
            ward_name=ward.name,
            city=ward.city,
            category=cat,
            title=f"[Sim] {title}",
            description=f"Live simulation event generated in {ward.name}.",
            latitude=round(ward.centroid_lat + rng.uniform(-0.01, 0.01), 6),
            longitude=round(ward.centroid_lng + rng.uniform(-0.01, 0.01), 6),
            status=ComplaintStatus.ESCALATED.value if sev["is_critical_hazard"] else ComplaintStatus.UNDER_REVIEW.value,
            severity_level=sev["severity_level"],
            priority_score=sev["computed_score"],
            classification_confidence=0.91,
            is_critical_hazard=sev["is_critical_hazard"],
            escalation_reason=sev["escalation_reason"],
            sla_deadline=now + timedelta(hours=dept.sla_hours if dept else 24),
            module_metadata=meta,
            is_synthetic=True,
        )
        db.add(comp)
        db.flush()
        db.add(
            SeverityAssessment(
                complaint_id=comp.id,
                public_safety_risk=sev["public_safety_risk"],
                public_health_risk=sev["public_health_risk"],
                affected_people_score=sev["affected_people_score"],
                traffic_exposure=sev["traffic_exposure"],
                environmental_impact=sev["environmental_impact"],
                infrastructure_damage=sev["infrastructure_damage"],
                computed_score=sev["computed_score"],
                severity_level=sev["severity_level"],
            )
        )
        created_complaints.append(comp.tracking_code)

    overflowed_bins = []
    bins = db.query(WasteBin).all()
    if bins and payload.overflow_bins_count > 0:
        sample_bins = rng.sample(bins, min(len(bins), payload.overflow_bins_count))
        for b in sample_bins:
            res = process_iot_telemetry(
                db=db,
                bin_code=b.bin_code,
                device_id=b.iot_device_id or f"ESP32-{b.bin_code}",
                distance_cm=round(rng.uniform(4.0, 14.0), 1),
                weight_kg=round(b.capacity_kg * rng.uniform(0.86, 0.99), 1),
                battery_pct=round(rng.uniform(60.0, 99.0), 1),
            )
            if res:
                overflowed_bins.append(res["bin_code"])

    moved_vehicles = 0
    if payload.move_vehicles:
        for v in db.query(Vehicle).filter(Vehicle.is_available == True).all():
            v.current_lat = round(v.current_lat + rng.uniform(-0.004, 0.004), 6)
            v.current_lng = round(v.current_lng + rng.uniform(-0.004, 0.004), 6)
            moved_vehicles += 1

    toggled_workers = []
    if payload.toggle_worker_absences > 0:
        workers = db.query(Worker).all()
        for w in rng.sample(workers, min(len(workers), payload.toggle_worker_absences)):
            w.is_available = not w.is_available
            toggled_workers.append({"employee_code": w.employee_code, "is_available": w.is_available})

    db.commit()
    log_audit(db, current_user, "simulation_step", "simulation", "city", {"new_complaints": len(created_complaints), "overflowed_bins": len(overflowed_bins)})
    return {
        "created_complaints": created_complaints,
        "overflowed_bins": overflowed_bins,
        "moved_vehicles": moved_vehicles,
        "toggled_workers": toggled_workers,
    }
