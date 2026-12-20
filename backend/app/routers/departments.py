import math
import random
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..auth import check_rate_limit, get_current_user, log_audit, require_roles
from ..database import Session, get_db
from ..models import (
    Assignment,
    Complaint,
    ComplaintImage,
    ComplaintStatus,
    Department,
    MitigationPlan,
    Route,
    SeverityLevel,
    User,
    UserRole,
    Vehicle,
    Worker,
)
from ..schemas import AssignmentCreateRequest, MitigationDecisionRequest, OfficerVerificationRequest, SpotResourcesMapRequest
from ..services.gis_service import estimate_road_travel, haversine_km
from ..services.mitigation_service import generate_mitigation_plan
from ..services.notification_service import create_notification, send_complaint_status_email
from ..services.severity_service import compute_severity_assessment
from ..services.storage import save_image_bytes
from ..services.verification_service import compute_dhash, compute_sha256, validate_image_file
from .complaints import serialize_complaint

router = APIRouter(prefix="/departments", tags=["Departments"], dependencies=[Depends(check_rate_limit)])


@router.get("")
def list_departments(db: Session = Depends(get_db)):
    depts = db.query(Department).order_by(Department.id).all()
    return [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "description": d.description,
            "sla_hours": d.sla_hours,
            "budget_allocated": d.budget_allocated,
            "budget_used": d.budget_used,
            "is_active": d.is_active,
        }
        for d in depts
    ]


@router.get("/dashboard/{dept_code}")
def get_department_dashboard(
    dept_code: str,
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    ward_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: float = 10.0,
    include_synthetic: bool = False,
    current_user: User = Depends(
        require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN, UserRole.INSPECTION_OFFICER)
    ),
    db: Session = Depends(get_db),
):
    dept = db.query(Department).filter(Department.code == dept_code).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    if current_user.role in (UserRole.DEPARTMENT_ADMIN.value, UserRole.INSPECTION_OFFICER.value):
        if current_user.department_id and current_user.department_id != dept.id:
            raise HTTPException(status_code=403, detail="Cross-department access denied")

    q = db.query(Complaint).filter(Complaint.department_id == dept.id)
    if not include_synthetic:
        q = q.filter(Complaint.is_synthetic == False)
    if ward_id is not None:
        q = q.filter(Complaint.ward_id == ward_id)
    if status_filter:
        q = q.filter(Complaint.status == status_filter)
    if severity_filter:
        q = q.filter(Complaint.severity_level == severity_filter)

    complaints = q.order_by(Complaint.priority_score.desc(), Complaint.created_at.desc()).limit(100).all()
    if lat is not None and lng is not None and ward_id is None:
        from ..services.gis_service import haversine_km
        complaints = [c for c in complaints if haversine_km(lat, lng, c.latitude, c.longitude) <= radius_km]
    w_q = db.query(Worker).filter(Worker.department_id == dept.id)
    v_q = db.query(Vehicle).filter(Vehicle.department_id == dept.id)
    if ward_id is not None:
        w_q = w_q.filter((Worker.ward_id == ward_id) | (Worker.ward_id.is_(None)))
        v_q = v_q.filter((Vehicle.ward_id == ward_id) | (Vehicle.ward_id.is_(None)))
    workers = w_q.all()
    vehicles = v_q.all()

    all_depts_map = {d.id: d for d in db.query(Department).all()}
    cross_w_q = db.query(Worker).filter(Worker.is_available == True)
    nearby_cross_workers = []
    for w in cross_w_q.all():
        d_km = haversine_km(lat, lng, w.current_lat, w.current_lng) if (lat is not None and lng is not None) else 0.0
        wd = all_depts_map.get(w.department_id)
        nearby_cross_workers.append(
            {
                "id": w.id,
                "employee_code": w.employee_code,
                "name": w.name,
                "role_title": w.role_title,
                "department_id": w.department_id,
                "department_code": wd.code if wd else None,
                "department_name": wd.name if wd else None,
                "is_available": w.is_available,
                "current_lat": w.current_lat,
                "current_lng": w.current_lng,
                "distance_km": round(d_km, 2),
            }
        )
    nearby_cross_workers.sort(key=lambda x: x["distance_km"])

    sev_counts = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    status_counts: dict[str, int] = {}
    for c in complaints:
        sev_counts[c.severity_level] = sev_counts.get(c.severity_level, 0) + 1
        status_counts[c.status] = status_counts.get(c.status, 0) + 1

    return {
        "department": {
            "id": dept.id,
            "code": dept.code,
            "name": dept.name,
            "description": dept.description,
            "sla_hours": dept.sla_hours,
            "budget_allocated": dept.budget_allocated,
            "budget_used": dept.budget_used,
        },
        "analytics": {
            "total_complaints": len(complaints),
            "severity_distribution": sev_counts,
            "status_distribution": status_counts,
            "available_workers": sum(1 for w in workers if w.is_available),
            "available_vehicles": sum(1 for v in vehicles if v.is_available),
        },
        "complaints": [serialize_complaint(c, include_private_citizen_info=True) for c in complaints],
        "workers": [
            {
                "id": w.id,
                "employee_code": w.employee_code,
                "name": w.name,
                "role_title": w.role_title,
                "department_code": dept.code,
                "shift": w.shift,
                "is_available": w.is_available,
                "assigned_hours_today": w.assigned_hours_today,
                "max_daily_hours": w.max_daily_hours,
                "current_lat": w.current_lat,
                "current_lng": w.current_lng,
                "is_synthetic": w.is_synthetic,
            }
            for w in workers
        ],
        "nearby_cross_sector_workers": nearby_cross_workers,
        "vehicles": [
            {
                "id": v.id,
                "registration_no": v.registration_no,
                "vehicle_type": v.vehicle_type,
                "capacity_kg": v.capacity_kg,
                "remaining_capacity_kg": v.remaining_capacity_kg,
                "is_available": v.is_available,
                "current_lat": v.current_lat,
                "current_lng": v.current_lng,
                "cost_per_km": v.cost_per_km,
                "is_synthetic": v.is_synthetic,
            }
            for v in vehicles
        ],
    }


@router.post("/complaints/{complaint_id}/verify")
def verify_or_reject_complaint(
    complaint_id: int,
    payload: OfficerVerificationRequest,
    current_user: User = Depends(
        require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN, UserRole.INSPECTION_OFFICER)
    ),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if current_user.role in (UserRole.DEPARTMENT_ADMIN.value, UserRole.INSPECTION_OFFICER.value):
        if current_user.department_id and c.department_id and current_user.department_id != c.department_id:
            raise HTTPException(status_code=403, detail="Complaint belongs to a different department")

    if payload.confirmed_department_id:
        c.department_id = payload.confirmed_department_id
        c.needs_manual_routing = False
    if payload.joint_department_ids is not None:
        c.joint_department_ids = payload.joint_department_ids
    if payload.module_metadata_updates:
        merged = dict(c.module_metadata or {})
        merged.update(payload.module_metadata_updates)
        c.module_metadata = merged

    if c.verification:
        c.verification.officer_decision = payload.decision
        c.verification.officer_id = current_user.id
        c.verification.officer_notes = payload.notes
        c.verification.verified_at = datetime.now(timezone.utc)

    if payload.decision == "rejected":
        c.status = ComplaintStatus.REJECTED.value
        c.rejection_reason = payload.rejection_reason or payload.notes or "Rejected upon inspection"
    elif payload.decision == "needs_evidence":
        c.status = ComplaintStatus.AWAITING_EVIDENCE.value
        c.rejection_reason = payload.notes or "Additional photo or location details requested"
    elif payload.decision == "duplicate":
        c.status = ComplaintStatus.DUPLICATE.value
        c.rejection_reason = payload.notes or "Marked duplicate of an active complaint"
    else:
        # Approved / Verified -> recalculate severity & generate mitigation plan
        c.status = ComplaintStatus.VERIFIED.value
        hours_wait = max(0.0, (datetime.now(timezone.utc) - (c.created_at.replace(tzinfo=timezone.utc) if c.created_at.tzinfo is None else c.created_at)).total_seconds() / 3600.0)
        sev = compute_severity_assessment(
            category=c.category,
            description=c.description,
            module_metadata=c.module_metadata or {},
            hours_waiting=hours_wait,
            inspection_adjustment=payload.inspection_adjustment,
        )
        final_score = payload.override_severity_score if payload.override_severity_score is not None else sev["computed_score"]
        if final_score >= 80:
            final_lvl = SeverityLevel.CRITICAL.value
        elif final_score >= 60:
            final_lvl = SeverityLevel.HIGH.value
        elif final_score >= 40:
            final_lvl = SeverityLevel.MEDIUM.value
        else:
            final_lvl = SeverityLevel.LOW.value

        c.priority_score = round(final_score, 2)
        c.severity_level = final_lvl
        if sev["is_critical_hazard"]:
            c.is_critical_hazard = True
            c.escalation_reason = sev["escalation_reason"]
            c.status = ComplaintStatus.ESCALATED.value

        if c.severity_assessment:
            c.severity_assessment.computed_score = round(final_score, 2)
            c.severity_assessment.severity_level = final_lvl
            c.severity_assessment.inspection_adjustment = payload.inspection_adjustment
            if payload.override_severity_score is not None:
                c.severity_assessment.overridden_by_id = current_user.id
                c.severity_assessment.override_reason = payload.override_reason or payload.notes

        # Generate mitigation plan
        veh = db.query(Vehicle).filter(Vehicle.department_id == c.department_id, Vehicle.is_available == True).first()
        road_route = estimate_road_travel(veh.current_lat, veh.current_lng, c.latitude, c.longitude) if veh else None
        mp_data = generate_mitigation_plan(c, road_route)
        if c.mitigation_plan:
            for k, v in mp_data.items():
                setattr(c.mitigation_plan, k, v)
        else:
            db.add(MitigationPlan(complaint_id=c.id, **mp_data))

    db.commit()
    db.refresh(c)

    create_notification(
        db,
        c.citizen_id,
        f"Complaint {c.tracking_code} Updated",
        f"Status changed to {c.status}. {payload.notes}".strip(),
        related_complaint_id=c.id,
    )
    send_complaint_status_email(db, c, notes=payload.notes)
    log_audit(db, current_user, f"complaint_verification_{payload.decision}", "complaint", c.id, {"status": c.status})
    return serialize_complaint(c, include_private_citizen_info=True)


VALID_WORKFLOW_STATUSES = {s.value for s in ComplaintStatus}


@router.post("/complaints/{complaint_id}/status")
async def update_complaint_workflow_status(
    complaint_id: int,
    status: str = Form(...),
    notes: str = Form(""),
    confirmed_department_id: Optional[int] = Form(None),
    evidence_image: Optional[UploadFile] = File(None),
    current_user: User = Depends(
        require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN, UserRole.INSPECTION_OFFICER)
    ),
    db: Session = Depends(get_db),
):
    """
    Allows department admins and inspection officers to update complaint progress directly
    (e.g., Under Review -> Verified -> In Progress [Under Work] -> Resolved -> Closed)
    and automatically dispatches a return email to the citizen's registered email address.
    """
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if current_user.role in (UserRole.DEPARTMENT_ADMIN.value, UserRole.INSPECTION_OFFICER.value):
        if current_user.department_id and c.department_id and current_user.department_id != c.department_id:
            raise HTTPException(status_code=403, detail="Complaint belongs to a different department")
    if status not in VALID_WORKFLOW_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status '{status}'")

    if confirmed_department_id is not None:
        c.department_id = confirmed_department_id
        c.needs_manual_routing = False

    c.status = status
    if status == ComplaintStatus.RESOLVED.value:
        c.resolved_at = datetime.now(timezone.utc)
    elif status in (ComplaintStatus.REJECTED.value, ComplaintStatus.AWAITING_EVIDENCE.value, ComplaintStatus.DUPLICATE.value):
        if notes:
            c.rejection_reason = notes
    elif status == ComplaintStatus.ESCALATED.value:
        c.is_critical_hazard = True
        if notes:
            c.escalation_reason = notes

    if status == ComplaintStatus.VERIFIED.value and not c.mitigation_plan:
        veh = db.query(Vehicle).filter(Vehicle.department_id == c.department_id, Vehicle.is_available == True).first()
        road_route = estimate_road_travel(veh.current_lat, veh.current_lng, c.latitude, c.longitude) if veh else None
        mp_data = generate_mitigation_plan(c, road_route)
        db.add(MitigationPlan(complaint_id=c.id, **mp_data))

    if evidence_image is not None:
        raw_bytes = await evidence_image.read()
        try:
            _, _, img = validate_image_file(raw_bytes, evidence_image.content_type or "image/jpeg")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        ext = evidence_image.filename.split(".")[-1] if evidence_image.filename and "." in evidence_image.filename else "jpg"
        path, url = save_image_bytes(raw_bytes, ext)
        db.add(
            ComplaintImage(
                complaint_id=c.id,
                evidence_stage="completion" if status == ComplaintStatus.RESOLVED.value else "inspection",
                file_path=path,
                file_url=url,
                mime_type=evidence_image.content_type or "image/jpeg",
                file_size_bytes=len(raw_bytes),
                sha256_hash=compute_sha256(raw_bytes),
                perceptual_hash=compute_dhash(img),
                width=img.size[0],
                height=img.size[1],
                uploaded_by_id=current_user.id,
            )
        )

    db.commit()
    db.refresh(c)

    note_text = notes.strip() or f"Department updated status to {status}."
    create_notification(
        db,
        c.citizen_id,
        f"Complaint {c.tracking_code}: {status}",
        note_text,
        related_complaint_id=c.id,
    )
    send_complaint_status_email(db, c, notes=note_text)
    log_audit(db, current_user, "complaint_status_updated", "complaint", c.id, {"status": status, "notes": note_text})
    return serialize_complaint(c, include_private_citizen_info=True)


@router.post("/mitigation/{complaint_id}/decision")
def decide_mitigation_plan(
    complaint_id: int,
    payload: MitigationDecisionRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c or not c.mitigation_plan:
        raise HTTPException(status_code=404, detail="Mitigation plan not found")
    if current_user.role == UserRole.DEPARTMENT_ADMIN.value and current_user.department_id and c.department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="Cross-department mitigation access denied")
    mp = c.mitigation_plan
    mp.status = payload.status
    mp.approved_by_id = current_user.id
    if payload.estimated_cost is not None:
        mp.estimated_cost = payload.estimated_cost
    if payload.expected_completion_hours is not None:
        mp.expected_completion_hours = payload.expected_completion_hours
    if payload.safety_measures is not None:
        mp.safety_measures = payload.safety_measures
    if payload.required_materials is not None:
        mp.required_materials = payload.required_materials
    if payload.status in ("approved", "modified") and c.status == ComplaintStatus.VERIFIED.value:
        c.status = ComplaintStatus.PRIORITIZED.value
    db.commit()
    send_complaint_status_email(db, c, notes=f"Mitigation plan {payload.status}.")
    log_audit(db, current_user, f"mitigation_{payload.status}", "mitigation_plan", mp.id)
    return serialize_complaint(c, include_private_citizen_info=True)


@router.post("/assign")
def assign_resource(
    payload: AssignmentCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    worker = db.query(Worker).filter(Worker.id == payload.worker_id).first()
    if not worker or not worker.is_available:
        raise HTTPException(status_code=400, detail="Selected worker is unavailable")
    if (
        not payload.allow_cross_sector
        and current_user.role == UserRole.DEPARTMENT_ADMIN.value
        and current_user.department_id
        and worker.department_id != current_user.department_id
    ):
        raise HTTPException(status_code=403, detail="Cannot assign worker from another department")

    vehicle = None
    if payload.vehicle_id:
        vehicle = db.query(Vehicle).filter(Vehicle.id == payload.vehicle_id).first()
        if not vehicle or not vehicle.is_available:
            raise HTTPException(status_code=400, detail="Selected vehicle is unavailable")
        if (
            not payload.allow_cross_sector
            and current_user.role == UserRole.DEPARTMENT_ADMIN.value
            and current_user.department_id
            and vehicle.department_id != current_user.department_id
        ):
            raise HTTPException(status_code=403, detail="Cannot assign vehicle from another department")

    complaint = None
    if payload.complaint_id:
        complaint = db.query(Complaint).filter(Complaint.id == payload.complaint_id).first()
        if not complaint:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if current_user.role == UserRole.DEPARTMENT_ADMIN.value and current_user.department_id and complaint.department_id and complaint.department_id != current_user.department_id:
            raise HTTPException(status_code=403, detail="Cannot assign complaint from another department")
        if not payload.allow_cross_sector and complaint.department_id and worker.department_id != complaint.department_id:
            raise HTTPException(status_code=400, detail="Worker department does not match complaint department")
        complaint.status = ComplaintStatus.ASSIGNED.value

    route_id = None
    if complaint:
        start_lat = vehicle.current_lat if vehicle else worker.current_lat
        start_lng = vehicle.current_lng if vehicle else worker.current_lng
        nav = estimate_road_travel(start_lat, start_lng, complaint.latitude, complaint.longitude)
        route_rec = Route(
            department_id=complaint.department_id or worker.department_id,
            vehicle_id=vehicle.id if vehicle else None,
            waypoints=[
                {"lat": start_lat, "lng": start_lng, "label": vehicle.registration_no if vehicle else worker.name},
                {"lat": complaint.latitude, "lng": complaint.longitude, "label": complaint.tracking_code, "complaint_id": complaint.id},
            ],
            polyline=nav.get("geometry", [[start_lat, start_lng], [complaint.latitude, complaint.longitude]]),
            total_distance_km=nav.get("distance_km", 0.0),
            estimated_duration_min=nav.get("duration_min", 0.0),
            estimated_fuel_liters=round(nav.get("distance_km", 0.0) / (vehicle.fuel_efficiency_km_per_l if vehicle else 12.0), 2),
            estimated_cost=round(nav.get("distance_km", 0.0) * (vehicle.cost_per_km if vehicle else 12.0), 2),
            routing_provider=nav.get("provider", "osrm_road_network"),
        )
        db.add(route_rec)
        db.flush()
        route_id = route_rec.id

    assignment = Assignment(
        complaint_id=payload.complaint_id,
        waste_bin_id=payload.waste_bin_id,
        department_id=complaint.department_id if complaint and complaint.department_id else worker.department_id,
        worker_id=worker.id,
        vehicle_id=vehicle.id if vehicle else None,
        route_id=route_id,
        assigned_by_id=current_user.id,
        priority_score=complaint.priority_score if complaint else 70.0,
        equipment_list=payload.equipment_list,
        notes=(f"{payload.notes} [Cross-sector nearby responder]" if payload.allow_cross_sector and complaint and worker.department_id != complaint.department_id else payload.notes).strip(),
        due_at=datetime.now(timezone.utc) + timedelta(hours=payload.due_hours),
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    if complaint:
        create_notification(
            db,
            complaint.citizen_id,
            f"Crew Assigned to {complaint.tracking_code}",
            f"Field crew {worker.name} has been assigned.",
            related_complaint_id=complaint.id,
        )
        send_complaint_status_email(db, complaint, notes=f"Field crew {worker.name} assigned. {payload.notes}".strip())
    if worker.user_id:
        create_notification(
            db,
            worker.user_id,
            "New Field Assignment",
            f"Assigned task #{assignment.id}: {complaint.title if complaint else 'Waste bin collection'}",
            related_complaint_id=complaint.id if complaint else None,
        )
    log_audit(db, current_user, "resource_assigned", "assignment", assignment.id, {"worker_id": worker.id, "vehicle_id": payload.vehicle_id})
    return {"assignment_id": assignment.id, "status": assignment.status, "worker_name": worker.name}


@router.post("/resources/vehicle")
def register_department_vehicle(
    registration_no: str = Form(...),
    vehicle_type: str = Form(...),
    capacity_kg: float = Form(2000.0),
    current_lat: float = Form(...),
    current_lng: float = Form(...),
    department_code: Optional[str] = Form(None),
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    dept_id = current_user.department_id
    if department_code and (current_user.role == UserRole.SUPER_ADMIN.value or not dept_id):
        dept = db.query(Department).filter(Department.code == department_code).first()
        if dept:
            dept_id = dept.id
    if not dept_id:
        raise HTTPException(status_code=400, detail="Department context required")
    if db.query(Vehicle).filter(Vehicle.registration_no == registration_no.strip()).first():
        raise HTTPException(status_code=400, detail="Vehicle registration already exists")
    v = Vehicle(
        department_id=dept_id,
        registration_no=registration_no.strip(),
        vehicle_type=vehicle_type.strip(),
        capacity_kg=capacity_kg,
        remaining_capacity_kg=capacity_kg,
        is_available=True,
        current_lat=current_lat,
        current_lng=current_lng,
        is_synthetic=False,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    log_audit(db, current_user, "vehicle_registered", "vehicle", v.id, {"registration_no": v.registration_no})
    return {"id": v.id, "registration_no": v.registration_no, "vehicle_type": v.vehicle_type}


@router.post("/resources/worker")
def register_department_worker(
    name: str = Form(...),
    employee_code: str = Form(...),
    role_title: str = Form("technician"),
    current_lat: float = Form(...),
    current_lng: float = Form(...),
    department_code: Optional[str] = Form(None),
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    dept_id = current_user.department_id
    if department_code and (current_user.role == UserRole.SUPER_ADMIN.value or not dept_id):
        dept = db.query(Department).filter(Department.code == department_code).first()
        if dept:
            dept_id = dept.id
    if not dept_id:
        raise HTTPException(status_code=400, detail="Department context required")
    if db.query(Worker).filter(Worker.employee_code == employee_code.strip()).first():
        raise HTTPException(status_code=400, detail="Employee code already exists")
    w = Worker(
        department_id=dept_id,
        employee_code=employee_code.strip(),
        name=name.strip(),
        role_title=role_title.strip(),
        is_available=True,
        current_lat=current_lat,
        current_lng=current_lng,
        is_synthetic=False,
    )
    db.add(w)
    db.commit()
    db.refresh(w)
    log_audit(db, current_user, "worker_registered", "worker", w.id, {"employee_code": w.employee_code})
    return {"id": w.id, "employee_code": w.employee_code, "name": w.name}


@router.post("/resources/spot-map")
def spot_resources_randomly_on_map(
    payload: SpotResourcesMapRequest,
    current_user: User = Depends(
        require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN, UserRole.INSPECTION_OFFICER, UserRole.FIELD_WORKER)
    ),
    db: Session = Depends(get_db),
):
    """
    Randomly spots/scatters active workers and vehicles across the operational map area around (lat, lng)
    so nearby responders are visible and ready to handle issues in any sector.
    """
    w_q = db.query(Worker)
    v_q = db.query(Vehicle)

    if not payload.include_all_sectors:
        target_dept_id = current_user.department_id
        if payload.department_code:
            dept = db.query(Department).filter(Department.code == payload.department_code).first()
            if dept:
                target_dept_id = dept.id
        if target_dept_id:
            w_q = w_q.filter(Worker.department_id == target_dept_id)
            v_q = v_q.filter(Vehicle.department_id == target_dept_id)

    workers = w_q.all()
    vehicles = v_q.all()

    def _random_point_near(center_lat: float, center_lng: float, radius_km: float) -> tuple[float, float]:
        r_km = radius_km * math.sqrt(random.uniform(0.08, 1.0))
        theta = random.uniform(0.0, 2.0 * math.pi)
        d_lat = (r_km / 111.0) * math.cos(theta)
        cos_lat = max(0.2, math.cos(math.radians(center_lat)))
        d_lng = (r_km / (111.0 * cos_lat)) * math.sin(theta)
        return round(center_lat + d_lat, 6), round(center_lng + d_lng, 6)

    for w in workers:
        w.current_lat, w.current_lng = _random_point_near(payload.lat, payload.lng, payload.radius_km)
    for v in vehicles:
        v.current_lat, v.current_lng = _random_point_near(payload.lat, payload.lng, payload.radius_km)

    db.commit()
    log_audit(
        db,
        current_user,
        "resources_spotted_on_map",
        "gis",
        f"{payload.lat:.4f},{payload.lng:.4f}",
        {"workers_spotted": len(workers), "vehicles_spotted": len(vehicles), "radius_km": payload.radius_km},
    )
    return {
        "workers_spotted": len(workers),
        "vehicles_spotted": len(vehicles),
        "center": {"lat": payload.lat, "lng": payload.lng},
        "workers": [
            {"id": w.id, "name": w.name, "current_lat": w.current_lat, "current_lng": w.current_lng}
            for w in workers
        ],
        "vehicles": [
            {"id": v.id, "registration_no": v.registration_no, "current_lat": v.current_lat, "current_lng": v.current_lng}
            for v in vehicles
        ],
    }
