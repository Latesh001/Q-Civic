import random
from fastapi import APIRouter, Depends, HTTPException

from ..auth import check_rate_limit, hash_password, log_audit, require_roles, serialize_user
from ..config import settings
from ..database import Session, func, get_db
from ..models import (
    Assignment,
    AuditLog,
    Complaint,
    ComplaintStatus,
    Department,
    EmailDispatchLog,
    Notification,
    QuantumJob,
    User,
    UserRole,
    Vehicle,
    Ward,
    WasteBin,
    Worker,
)
from ..schemas import DepartmentCreateRequest, StaffCreateRequest, VehicleCreateRequest, WardCreateRequest

router = APIRouter(prefix="/admin", tags=["Super Admin"], dependencies=[Depends(check_rate_limit)])


@router.get("/overview")
def get_command_center_overview(
    department_code: str | None = None,
    ward_id: int | None = None,
    lat: float | None = None,
    lng: float | None = None,
    radius_km: float = 15.0,
    severity: str | None = None,
    status_filter: str | None = None,
    include_synthetic: bool = False,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    q = db.query(Complaint)
    if not include_synthetic:
        q = q.filter(Complaint.is_synthetic == False)
    if department_code:
        dept = db.query(Department).filter(Department.code == department_code).first()
        if dept:
            q = q.filter(Complaint.department_id == dept.id)
    if ward_id:
        q = q.filter(Complaint.ward_id == ward_id)
    if severity:
        q = q.filter(Complaint.severity_level == severity)
    if status_filter:
        q = q.filter(Complaint.status == status_filter)

    complaints = q.all()
    if lat is not None and lng is not None and ward_id is None:
        from ..services.gis_service import haversine_km
        complaints = [c for c in complaints if haversine_km(lat, lng, c.latitude, c.longitude) <= radius_km]
    departments = db.query(Department).all()
    wards = db.query(Ward).all()
    w_q = db.query(Worker)
    v_q = db.query(Vehicle)
    if not include_synthetic:
        w_q = w_q.filter(Worker.is_synthetic == False)
        v_q = v_q.filter(Vehicle.is_synthetic == False)
    workers = w_q.all()
    vehicles = v_q.all()
    dept_code_map = {d.id: d.code for d in departments}
    bins_q = db.query(WasteBin)
    if not include_synthetic:
        bins_q = bins_q.filter(WasteBin.is_synthetic == False)
    bins = bins_q.all()
    quantum_jobs_count = db.query(func.count(QuantumJob.id)).scalar() or 0

    ward_heatmap = []
    for w in wards:
        w_comps = [c for c in complaints if c.ward_id == w.id]
        ward_heatmap.append(
            {
                "ward_id": w.id,
                "code": w.code,
                "name": w.name,
                "city": w.city,
                "zone": w.zone,
                "centroid_lat": w.centroid_lat,
                "centroid_lng": w.centroid_lng,
                "boundary_polygon": w.boundary_polygon,
                "total_complaints": len(w_comps),
                "critical_count": sum(1 for c in w_comps if c.severity_level == "Critical"),
                "avg_priority": round(sum(c.priority_score for c in w_comps) / len(w_comps), 1) if w_comps else 0.0,
            }
        )

    dept_perf = []
    for d in departments:
        d_comps = [c for c in complaints if c.department_id == d.id]
        resolved = sum(1 for c in d_comps if c.status in (ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value))
        dept_perf.append(
            {
                "id": d.id,
                "code": d.code,
                "name": d.name,
                "total": len(d_comps),
                "resolved": resolved,
                "resolution_rate_pct": round((resolved / len(d_comps)) * 100.0, 1) if d_comps else 0.0,
                "budget_allocated": d.budget_allocated,
                "budget_used": d.budget_used,
            }
        )

    unresolved_critical = [
        {
            "id": c.id,
            "tracking_code": c.tracking_code,
            "title": c.title,
            "category": c.category,
            "ward_name": c.ward_name,
            "status": c.status,
            "priority_score": c.priority_score,
            "escalation_reason": c.escalation_reason,
        }
        for c in complaints
        if c.severity_level == "Critical" and c.status not in (ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value)
    ][:20]

    return {
        "kpis": {
            "total_complaints": len(complaints),
            "unresolved_critical": len(unresolved_critical),
            "resolved_total": sum(1 for c in complaints if c.status in (ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value)),
            "available_workers": sum(1 for w in workers if w.is_available),
            "total_workers": len(workers),
            "available_vehicles": sum(1 for v in vehicles if v.is_available),
            "total_vehicles": len(vehicles),
            "overflowing_bins": sum(1 for b in bins if b.fill_level_pct >= 85.0),
            "quantum_runs": quantum_jobs_count,
            "total_budget_allocated": sum(d.budget_allocated for d in departments),
            "total_budget_used": round(sum(d.budget_used for d in departments), 2),
        },
        "ward_heatmap": ward_heatmap,
        "department_performance": dept_perf,
        "unresolved_critical_list": unresolved_critical,
        "complaints": [
            {
                "id": c.id,
                "tracking_code": c.tracking_code,
                "title": c.title,
                "category": c.category,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "status": c.status,
                "severity_level": c.severity_level,
                "priority_score": c.priority_score,
                "ward_name": c.ward_name,
            }
            for c in complaints[:100]
        ],
        "workers": [
            {
                "id": w.id,
                "name": w.name,
                "role_title": w.role_title,
                "department_code": dept_code_map.get(w.department_id),
                "current_lat": w.current_lat,
                "current_lng": w.current_lng,
                "is_available": w.is_available,
            }
            for w in workers
        ],
        "vehicles": [
            {
                "id": v.id,
                "registration_no": v.registration_no,
                "vehicle_type": v.vehicle_type,
                "current_lat": v.current_lat,
                "current_lng": v.current_lng,
                "is_available": v.is_available,
            }
            for v in vehicles
        ],
    }


@router.get("/users")
def list_users(
    role: str | None = None,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    users = q.order_by(User.id.desc()).limit(150).all()
    return [serialize_user(u) for u in users]


@router.post("/staff")
def create_staff_account(
    payload: StaffCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.query(User).filter((User.email == payload.email.lower()) | (User.mobile_number == payload.mobile_number)).first():
        raise HTTPException(status_code=400, detail="Email or mobile already registered")
    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")

    user = User(
        full_name=payload.full_name,
        email=payload.email.lower(),
        mobile_number=payload.mobile_number,
        password_hash=hash_password(payload.password),
        role=payload.role,
        department_id=dept.id,
        city=payload.city,
        locality=payload.locality,
        is_verified=True,
        is_approved=True,
        is_active=True,
    )
    db.add(user)
    db.flush()

    if payload.role in (UserRole.FIELD_WORKER.value, UserRole.INSPECTION_OFFICER.value):
        w_lat = payload.current_lat if payload.current_lat is not None else round(17.3850 + random.uniform(-0.015, 0.015), 6)
        w_lng = payload.current_lng if payload.current_lng is not None else round(78.4867 + random.uniform(-0.015, 0.015), 6)
        db.add(
            Worker(
                user_id=user.id,
                department_id=dept.id,
                employee_code=f"EMP-{user.id:04d}",
                name=user.full_name,
                role_title=payload.role_title or ("inspector" if payload.role == UserRole.INSPECTION_OFFICER.value else "technician"),
                skills=payload.skills or [dept.code],
                is_available=True,
                current_lat=w_lat,
                current_lng=w_lng,
                is_synthetic=False,
            )
        )
    db.commit()
    log_audit(db, current_user, "staff_created", "user", user.id, {"role": payload.role, "department_id": dept.id})
    return serialize_user(user)


@router.post("/users/{user_id}/approve")
def approve_or_toggle_user(
    user_id: int,
    approved: bool = True,
    active: bool = True,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    u.is_approved = approved
    u.is_active = active
    db.commit()
    log_audit(db, current_user, "user_approval_updated", "user", u.id, {"approved": approved, "active": active})
    return serialize_user(u)


@router.post("/departments")
def create_department(
    payload: DepartmentCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.query(Department).filter(Department.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Department code already exists")
    d = Department(**payload.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    log_audit(db, current_user, "department_created", "department", d.id, {"code": d.code})
    return d.to_mongo_doc()


@router.post("/wards")
def create_ward(
    payload: WardCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.query(Ward).filter(Ward.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Ward code already exists")
    w = Ward(**payload.model_dump())
    db.add(w)
    db.commit()
    db.refresh(w)
    log_audit(db, current_user, "ward_created", "ward", w.id, {"code": w.code})
    return w.to_mongo_doc()


@router.post("/vehicles")
def create_vehicle(
    payload: VehicleCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.query(Vehicle).filter(Vehicle.registration_no == payload.registration_no).first():
        raise HTTPException(status_code=400, detail="Vehicle registration already exists")
    v = Vehicle(**payload.model_dump(), remaining_capacity_kg=payload.capacity_kg)
    db.add(v)
    db.commit()
    db.refresh(v)
    log_audit(db, current_user, "vehicle_created", "vehicle", v.id, {"registration_no": v.registration_no})
    return v.to_mongo_doc()


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 80,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor_id": l.actor_id,
            "actor_role": l.actor_role,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@router.get("/database-summary")
def get_database_storage_summary(
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Returns live database connection info, table row counts, and sanitized recent records
    across core entities so administrators can verify and understand persisted user & app data.
    """
    dialect = f"mongodb ({settings.MONGODB_DB_NAME})"
    counts = {
        "departments": db.query(func.count(Department.id)).scalar() or 0,
        "users": db.query(func.count(User.id)).scalar() or 0,
        "workers": db.query(func.count(Worker.id)).scalar() or 0,
        "vehicles": db.query(func.count(Vehicle.id)).scalar() or 0,
        "complaints": db.query(func.count(Complaint.id)).scalar() or 0,
        "assignments": db.query(func.count(Assignment.id)).scalar() or 0,
        "quantum_jobs": db.query(func.count(QuantumJob.id)).scalar() or 0,
        "waste_bins": db.query(func.count(WasteBin.id)).scalar() or 0,
        "notifications": db.query(func.count(Notification.id)).scalar() or 0,
        "email_dispatch_logs": db.query(func.count(EmailDispatchLog.id)).scalar() or 0,
        "audit_logs": db.query(func.count(AuditLog.id)).scalar() or 0,
    }
    depts = {d.id: d.code for d in db.query(Department).all()}
    return {
        "database_engine": dialect,
        "table_counts": counts,
        "recent_records": {
            "users": [serialize_user(u) for u in db.query(User).order_by(User.id.desc()).limit(10).all()],
            "workers": [
                {
                    "id": w.id,
                    "employee_code": w.employee_code,
                    "name": w.name,
                    "role_title": w.role_title,
                    "department_code": depts.get(w.department_id),
                    "current_lat": w.current_lat,
                    "current_lng": w.current_lng,
                    "is_available": w.is_available,
                }
                for w in db.query(Worker).order_by(Worker.id.desc()).limit(10).all()
            ],
            "assignments": [
                {
                    "id": a.id,
                    "complaint_id": a.complaint_id,
                    "worker_id": a.worker_id,
                    "vehicle_id": a.vehicle_id,
                    "status": a.status,
                    "notes": a.notes,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in db.query(Assignment).order_by(Assignment.id.desc()).limit(10).all()
            ],
            "quantum_jobs": [
                {
                    "id": q.id,
                    "job_type": q.job_type,
                    "solver_used": q.solver_used,
                    "qubit_count": q.qubit_count,
                    "objective_value": q.objective_value,
                    "execution_time_ms": q.execution_time_ms,
                }
                for q in db.query(QuantumJob).order_by(QuantumJob.id.desc()).limit(10).all()
            ],
            "email_dispatch_logs": [
                {
                    "id": e.id,
                    "recipient_email": e.recipient_email,
                    "complaint_status": e.complaint_status,
                    "delivery_mode": e.delivery_mode,
                    "sent_at": e.sent_at.isoformat() if e.sent_at else None,
                }
                for e in db.query(EmailDispatchLog).order_by(EmailDispatchLog.id.desc()).limit(10).all()
            ],
        },
    }


@router.get("/report")
def export_municipal_report(
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    """Downloadable municipal analytics summary JSON report."""
    overview = get_command_center_overview(current_user=current_user, db=db)
    return {
        "generated_by": current_user.email,
        "report_type": "Q-Civic Municipal Operations & Quantum Resource Report",
        **overview,
    }
