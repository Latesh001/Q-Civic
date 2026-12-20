import math
import random
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..auth import check_rate_limit, log_audit, require_roles
from ..database import Session, get_db
from ..models import (
    Assignment,
    Complaint,
    ComplaintImage,
    ComplaintStatus,
    Department,
    Route,
    User,
    UserRole,
    Vehicle,
    WasteBin,
    Worker,
)
from ..services.gis_service import estimate_road_travel, haversine_km
from ..services.notification_service import create_notification, send_complaint_status_email
from ..services.storage import save_image_bytes
from ..services.verification_service import compute_dhash, compute_sha256, validate_image_file
from .complaints import serialize_complaint

router = APIRouter(prefix="/field", tags=["Field Officer & Worker"], dependencies=[Depends(check_rate_limit)])


@router.get("/inspection-queue")
def get_inspection_queue(
    ward_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: float = 15.0,
    include_synthetic: bool = False,
    current_user: User = Depends(require_roles(UserRole.INSPECTION_OFFICER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    q = db.query(Complaint).filter(
        Complaint.status.in_([
            ComplaintStatus.SUBMITTED.value,
            ComplaintStatus.UNDER_REVIEW.value,
            ComplaintStatus.REOPENED.value,
            ComplaintStatus.ESCALATED.value,
        ])
    )
    if not include_synthetic:
        q = q.filter(Complaint.is_synthetic == False)
    if ward_id is not None:
        q = q.filter(Complaint.ward_id == ward_id)
    if current_user.role != UserRole.SUPER_ADMIN.value and current_user.department_id:
        q = q.filter(Complaint.department_id == current_user.department_id)
    items = q.order_by(Complaint.priority_score.desc(), Complaint.created_at.asc()).limit(80).all()
    if lat is not None and lng is not None and ward_id is None:
        items = [c for c in items if haversine_km(lat, lng, c.latitude, c.longitude) <= radius_km]
    return [serialize_complaint(c, include_private_citizen_info=True) for c in items]


@router.get("/assignments")
def get_my_assignments(
    ward_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: float = 15.0,
    current_user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.INSPECTION_OFFICER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    worker = db.query(Worker).filter(Worker.user_id == current_user.id).first()
    q = db.query(Assignment)
    if worker and current_user.role == UserRole.FIELD_WORKER.value:
        q = q.filter(Assignment.worker_id == worker.id)
    elif current_user.department_id and current_user.role != UserRole.SUPER_ADMIN.value:
        q = q.filter(Assignment.department_id == current_user.department_id)

    items = q.order_by(Assignment.created_at.desc()).limit(60).all()
    out = []
    for a in items:
        veh = db.query(Vehicle).filter(Vehicle.id == a.vehicle_id).first() if a.vehicle_id else None
        route = db.query(Route).filter(Route.id == a.route_id).first() if a.route_id else None
        wb = db.query(WasteBin).filter(WasteBin.id == a.waste_bin_id).first() if a.waste_bin_id else None
        comp = a.complaint
        if ward_id is not None:
            comp_match = comp is not None and comp.ward_id == ward_id
            bin_match = wb is not None and wb.ward_id == ward_id
            if not (comp_match or bin_match):
                continue
        elif lat is not None and lng is not None:
            t_lat = comp.latitude if comp else (wb.latitude if wb else None)
            t_lng = comp.longitude if comp else (wb.longitude if wb else None)
            if t_lat is not None and t_lng is not None and haversine_km(lat, lng, t_lat, t_lng) > radius_km:
                continue

        nav_route = None
        if route:
            nav_route = {"polyline": route.polyline, "total_distance_km": route.total_distance_km, "estimated_duration_min": route.estimated_duration_min}
        elif comp and veh:
            nav_route = estimate_road_travel(veh.current_lat, veh.current_lng, comp.latitude, comp.longitude)
        elif comp and a.worker:
            nav_route = estimate_road_travel(a.worker.current_lat, a.worker.current_lng, comp.latitude, comp.longitude)
        elif wb and veh:
            nav_route = estimate_road_travel(veh.current_lat, veh.current_lng, wb.latitude, wb.longitude)

        out.append(
            {
                "id": a.id,
                "status": a.status,
                "priority_score": a.priority_score,
                "equipment_list": a.equipment_list,
                "notes": a.notes,
                "due_at": a.due_at.isoformat() if a.due_at else None,
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
                "worker": {"id": a.worker.id, "name": a.worker.name, "role_title": a.worker.role_title} if a.worker else None,
                "vehicle": {
                    "id": veh.id,
                    "registration_no": veh.registration_no,
                    "vehicle_type": veh.vehicle_type,
                    "remaining_capacity_kg": veh.remaining_capacity_kg,
                }
                if veh
                else None,
                "complaint": serialize_complaint(comp) if comp else None,
                "waste_bin": {
                    "id": wb.id,
                    "bin_code": wb.bin_code,
                    "location_name": wb.location_name,
                    "latitude": wb.latitude,
                    "longitude": wb.longitude,
                    "fill_level_pct": wb.fill_level_pct,
                }
                if wb
                else None,
                "navigation_route": nav_route,
            }
        )
    return out


@router.post("/assignments/{assignment_id}/update")
async def update_assignment_progress(
    assignment_id: int,
    status: str = Form(...),
    notes: str = Form(""),
    completion_image: Optional[UploadFile] = File(None),
    current_user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.INSPECTION_OFFICER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    a = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if current_user.role == UserRole.FIELD_WORKER.value:
        worker = db.query(Worker).filter(Worker.user_id == current_user.id).first()
        if not worker or a.worker_id != worker.id:
            raise HTTPException(status_code=403, detail="Assignment is not assigned to you")
    elif current_user.role != UserRole.SUPER_ADMIN.value and current_user.department_id and a.department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="Cross-department assignment update denied")
    if status not in ("accepted", "in_progress", "completed", "rejected"):
        raise HTTPException(status_code=400, detail="Invalid assignment status")

    a.status = status
    if notes:
        a.notes = f"{a.notes}\n[{current_user.full_name}]: {notes}".strip()

    if a.complaint:
        comp = a.complaint
        if status == "in_progress":
            comp.status = ComplaintStatus.IN_PROGRESS.value
        elif status == "completed":
            comp.status = ComplaintStatus.RESOLVED.value
            comp.resolved_at = datetime.now(timezone.utc)
            a.completed_at = datetime.now(timezone.utc)
            if a.worker:
                a.worker.assigned_hours_today = round((a.worker.assigned_hours_today or 0.0) + 1.5, 2)

        if completion_image is not None:
            raw_bytes = await completion_image.read()
            try:
                _, _, img = validate_image_file(raw_bytes, completion_image.content_type or "image/jpeg")
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            ext = completion_image.filename.split(".")[-1] if completion_image.filename and "." in completion_image.filename else "jpg"
            path, url = save_image_bytes(raw_bytes, ext)
            db.add(
                ComplaintImage(
                    complaint_id=comp.id,
                    evidence_stage="completion",
                    file_path=path,
                    file_url=url,
                    mime_type=completion_image.content_type or "image/jpeg",
                    file_size_bytes=len(raw_bytes),
                    sha256_hash=compute_sha256(raw_bytes),
                    perceptual_hash=compute_dhash(img),
                    width=img.size[0],
                    height=img.size[1],
                    uploaded_by_id=current_user.id,
                )
            )

        create_notification(
            db,
            comp.citizen_id,
            f"Complaint {comp.tracking_code} {comp.status}",
            f"Field update: {notes or status}.",
            related_complaint_id=comp.id,
        )
        send_complaint_status_email(db, comp, notes=notes or f"Field status updated to {comp.status}")

    if a.waste_bin_id and status == "completed":
        wb = db.query(WasteBin).filter(WasteBin.id == a.waste_bin_id).first()
        if wb:
            wb.fill_level_pct = 5.0
            wb.current_weight_kg = 10.0
            wb.status = "collected"
            wb.last_collected_at = datetime.now(timezone.utc)
            wb.collection_priority = 5.0

    db.commit()
    log_audit(db, current_user, f"assignment_{status}", "assignment", a.id)
    return {"assignment_id": a.id, "status": a.status, "complaint_status": a.complaint.status if a.complaint else None}


def _ensure_worker_profile_for_user(db: Session, current_user: User, lat: Optional[float] = None, lng: Optional[float] = None) -> Worker:
    worker = db.query(Worker).filter(Worker.user_id == current_user.id).first()
    if worker:
        return worker
    dept_id = current_user.department_id
    if not dept_id:
        first_dept = db.query(Department).order_by(Department.id).first()
        dept_id = first_dept.id if first_dept else 1
    w_lat = lat if lat is not None else 17.3850 + random.uniform(-0.01, 0.01)
    w_lng = lng if lng is not None else 78.4867 + random.uniform(-0.01, 0.01)
    worker = Worker(
        user_id=current_user.id,
        department_id=dept_id,
        employee_code=f"RSP-{current_user.id:04d}",
        name=current_user.full_name,
        role_title="inspector" if current_user.role == UserRole.INSPECTION_OFFICER.value else "responder",
        skills=["cross_sector"],
        is_available=True,
        current_lat=round(w_lat, 6),
        current_lng=round(w_lng, 6),
        is_synthetic=False,
    )
    db.add(worker)
    db.flush()
    return worker


@router.post("/worker-location")
def update_my_worker_location(
    lat: float = Form(...),
    lng: float = Form(...),
    randomize_nearby: bool = Form(False),
    current_user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.INSPECTION_OFFICER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    """Updates (or randomly spots nearby) the field responder's live map coordinates in the database."""
    worker = _ensure_worker_profile_for_user(db, current_user, lat, lng)
    if randomize_nearby:
        r_km = 2.5 * math.sqrt(random.uniform(0.1, 1.0))
        theta = random.uniform(0.0, 2.0 * math.pi)
        worker.current_lat = round(lat + (r_km / 111.0) * math.cos(theta), 6)
        worker.current_lng = round(lng + (r_km / (111.0 * max(0.2, math.cos(math.radians(lat))))) * math.sin(theta), 6)
    else:
        worker.current_lat = round(lat, 6)
        worker.current_lng = round(lng, 6)
    db.commit()
    db.refresh(worker)
    return {
        "worker_id": worker.id,
        "name": worker.name,
        "current_lat": worker.current_lat,
        "current_lng": worker.current_lng,
    }


@router.get("/nearby-open-issues")
def get_nearby_open_issues_across_sectors(
    lat: float,
    lng: float,
    radius_km: float = 12.0,
    include_synthetic: bool = False,
    current_user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.INSPECTION_OFFICER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Lists open/unassigned civic issues across ALL municipal sectors near (lat, lng),
    enabling nearby workers/officers spotted on the map to take responsibility in any sector.
    """
    q = db.query(Complaint).filter(
        Complaint.status.in_([
            ComplaintStatus.SUBMITTED.value,
            ComplaintStatus.UNDER_REVIEW.value,
            ComplaintStatus.VERIFIED.value,
            ComplaintStatus.PRIORITIZED.value,
            ComplaintStatus.REOPENED.value,
            ComplaintStatus.ESCALATED.value,
        ])
    )
    if not include_synthetic:
        q = q.filter(Complaint.is_synthetic == False)

    active_assigned_cids = {
        a.complaint_id
        for a in db.query(Assignment.complaint_id)
        .filter(Assignment.complaint_id.isnot(None), Assignment.status.in_(["assigned", "accepted", "in_progress"]))
        .all()
    }
    depts = {d.id: d for d in db.query(Department).all()}
    issues = []
    for c in q.order_by(Complaint.priority_score.desc()).limit(150).all():
        if c.id in active_assigned_cids:
            continue
        dist = haversine_km(lat, lng, c.latitude, c.longitude)
        if dist <= radius_km:
            travel = estimate_road_travel(lat, lng, c.latitude, c.longitude)
            d = depts.get(c.department_id)
            serialized = serialize_complaint(c, include_private_citizen_info=False)
            serialized["distance_km"] = round(dist, 2)
            serialized["road_distance_km"] = travel["distance_km"]
            serialized["eta_min"] = travel["duration_min"]
            serialized["sector_name"] = d.name if d else c.category
            issues.append(serialized)

    issues.sort(key=lambda x: (x["distance_km"], -x["priority_score"]))
    worker = db.query(Worker).filter(Worker.user_id == current_user.id).first()
    all_workers = db.query(Worker).filter(Worker.is_synthetic == False).all()
    return {
        "worker_pin": {
            "id": worker.id,
            "name": worker.name,
            "current_lat": worker.current_lat,
            "current_lng": worker.current_lng,
        }
        if worker
        else None,
        "spotted_workers": [
            {
                "id": w.id,
                "name": w.name,
                "role_title": w.role_title,
                "department_code": depts[w.department_id].code if w.department_id in depts else None,
                "current_lat": w.current_lat,
                "current_lng": w.current_lng,
                "is_available": w.is_available,
            }
            for w in all_workers
        ],
        "issues": issues[:50],
    }


@router.post("/issues/{complaint_id}/claim")
def claim_nearby_issue_any_sector(
    complaint_id: int,
    lat: Optional[float] = Form(None),
    lng: Optional[float] = Form(None),
    notes: str = Form("Nearby field responder took responsibility via map dispatch"),
    current_user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.INSPECTION_OFFICER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Allows any nearby Field Worker / Officer on the map to take responsibility for an open issue
    in ANY municipal sector, persisting the assignment, road route, notification, and citizen email.
    """
    comp = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if comp.status in (ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value, ComplaintStatus.REJECTED.value):
        raise HTTPException(status_code=400, detail=f"Cannot claim complaint already in '{comp.status}' state")

    existing_active = (
        db.query(Assignment)
        .filter(Assignment.complaint_id == comp.id, Assignment.status.in_(["assigned", "accepted", "in_progress"]))
        .first()
    )
    if existing_active:
        raise HTTPException(status_code=400, detail="Complaint is already actively assigned to another responder")

    worker = _ensure_worker_profile_for_user(db, current_user, lat, lng)
    if lat is not None and lng is not None:
        worker.current_lat = round(lat, 6)
        worker.current_lng = round(lng, 6)

    # Optionally pair with nearest available vehicle (prefer issue department, fallback to responder department)
    veh = (
        db.query(Vehicle)
        .filter(Vehicle.department_id == comp.department_id, Vehicle.is_available == True)
        .first()
        if comp.department_id
        else None
    )
    if not veh:
        veh = db.query(Vehicle).filter(Vehicle.department_id == worker.department_id, Vehicle.is_available == True).first()

    start_lat = worker.current_lat
    start_lng = worker.current_lng
    nav = estimate_road_travel(start_lat, start_lng, comp.latitude, comp.longitude)

    route_rec = Route(
        department_id=comp.department_id or worker.department_id,
        vehicle_id=veh.id if veh else None,
        waypoints=[
            {"lat": start_lat, "lng": start_lng, "label": worker.name},
            {"lat": comp.latitude, "lng": comp.longitude, "label": comp.tracking_code, "complaint_id": comp.id},
        ],
        polyline=nav.get("geometry", [[start_lat, start_lng], [comp.latitude, comp.longitude]]),
        total_distance_km=nav.get("distance_km", 0.0),
        estimated_duration_min=nav.get("duration_min", 0.0),
        estimated_fuel_liters=round(nav.get("distance_km", 0.0) / (veh.fuel_efficiency_km_per_l if veh else 14.0), 2),
        estimated_cost=round(nav.get("distance_km", 0.0) * (veh.cost_per_km if veh else 10.0), 2),
        routing_provider=nav.get("provider", "osrm_road_network"),
    )
    db.add(route_rec)
    db.flush()

    comp.status = ComplaintStatus.ASSIGNED.value
    assignment = Assignment(
        complaint_id=comp.id,
        department_id=comp.department_id or worker.department_id,
        worker_id=worker.id,
        vehicle_id=veh.id if veh else None,
        route_id=route_rec.id,
        assigned_by_id=current_user.id,
        priority_score=comp.priority_score,
        status="accepted",
        equipment_list=["Rapid Field Response Kit"],
        notes=f"{notes} ({nav['distance_km']} km away, ETA {nav['duration_min']} min)",
        due_at=datetime.now(timezone.utc) + timedelta(hours=12),
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    create_notification(
        db,
        comp.citizen_id,
        f"Nearby Responder Claimed {comp.tracking_code}",
        f"{worker.name} ({nav['distance_km']} km away) took responsibility to resolve this issue.",
        related_complaint_id=comp.id,
    )
    send_complaint_status_email(
        db,
        comp,
        notes=f"Nearby field responder {worker.name} ({nav['distance_km']} km away) accepted responsibility to handle this issue.",
    )
    log_audit(
        db,
        current_user,
        "nearby_worker_claimed_issue",
        "assignment",
        assignment.id,
        {"complaint_id": comp.id, "worker_id": worker.id, "distance_km": nav["distance_km"]},
    )
    return {
        "assignment_id": assignment.id,
        "complaint_id": comp.id,
        "tracking_code": comp.tracking_code,
        "worker_name": worker.name,
        "distance_km": nav["distance_km"],
        "eta_min": nav["duration_min"],
        "status": assignment.status,
    }
