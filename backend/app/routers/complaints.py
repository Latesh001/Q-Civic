import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..auth import check_rate_limit, get_current_user, log_audit, require_roles
from ..database import Session, get_db
from ..models import (
    Complaint,
    ComplaintImage,
    ComplaintStatus,
    Department,
    EmailDispatchLog,
    Feedback,
    SeverityAssessment,
    User,
    UserRole,
    VerificationResult,
)
from ..schemas import FeedbackRequest, ReconsiderRequest
from ..services.gis_service import haversine_km, resolve_ward_for_coordinates, reverse_geocode_osm
from ..services.notification_service import create_notification, send_complaint_status_email
from ..services.severity_service import compute_severity_assessment
from ..services.storage import save_image_bytes
from ..services.verification_service import classify_complaint_category_and_department, verify_complaint_evidence
from quantum_engine.qml_classifier import qml_verifier

router = APIRouter(prefix="/complaints", tags=["Complaints"], dependencies=[Depends(check_rate_limit)])


def serialize_complaint(c: Complaint, include_private_citizen_info: bool = False) -> dict:
    data = {
        "id": c.id,
        "tracking_code": c.tracking_code,
        "citizen_id": c.citizen_id,
        "department_id": c.department_id,
        "department_code": c.department.code if c.department else None,
        "department_name": c.department.name if c.department else None,
        "joint_department_ids": c.joint_department_ids or [],
        "ward_id": c.ward_id,
        "ward_name": c.ward_name,
        "category": c.category,
        "title": c.title,
        "description": c.description,
        "voice_transcript": c.voice_transcript,
        "language": c.language,
        "latitude": c.latitude,
        "longitude": c.longitude,
        "location_accuracy_m": c.location_accuracy_m,
        "location_manually_corrected": c.location_manually_corrected,
        "city": c.city,
        "street_name": c.street_name,
        "approximate_address": c.approximate_address,
        "status": c.status,
        "severity_level": c.severity_level,
        "priority_score": c.priority_score,
        "classification_confidence": c.classification_confidence,
        "needs_manual_routing": c.needs_manual_routing,
        "is_critical_hazard": c.is_critical_hazard,
        "escalation_reason": c.escalation_reason,
        "rejection_reason": c.rejection_reason,
        "reconsideration_note": c.reconsideration_note,
        "sla_deadline": c.sla_deadline.isoformat() if c.sla_deadline else None,
        "module_metadata": c.module_metadata or {},
        "is_synthetic": c.is_synthetic,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
        "images": [
            {
                "id": img.id,
                "evidence_stage": img.evidence_stage,
                "file_url": img.file_url,
                "sha256_hash": img.sha256_hash,
                "perceptual_hash": img.perceptual_hash,
                "created_at": img.created_at.isoformat() if img.created_at else None,
            }
            for img in (c.images or [])
        ],
        "verification": {
            "recommended_status": c.verification.recommended_status,
            "confidence": c.verification.confidence,
            "quality_score": c.verification.quality_score,
            "manipulation_score": c.verification.manipulation_score,
            "location_consistency_score": c.verification.location_consistency_score,
            "detected_inconsistencies": c.verification.detected_inconsistencies,
            "qml_label": c.verification.qml_label,
            "qml_confidence": c.verification.qml_confidence,
            "classical_vs_qml_details": c.verification.classical_vs_qml_details,
            "officer_decision": c.verification.officer_decision,
            "officer_notes": c.verification.officer_notes,
        }
        if c.verification
        else None,
        "severity_assessment": {
            "computed_score": c.severity_assessment.computed_score,
            "severity_level": c.severity_assessment.severity_level,
            "public_safety_risk": c.severity_assessment.public_safety_risk,
            "public_health_risk": c.severity_assessment.public_health_risk,
            "affected_people_score": c.severity_assessment.affected_people_score,
            "traffic_exposure": c.severity_assessment.traffic_exposure,
            "environmental_impact": c.severity_assessment.environmental_impact,
            "infrastructure_damage": c.severity_assessment.infrastructure_damage,
            "waiting_time_penalty": c.severity_assessment.waiting_time_penalty,
            "override_reason": c.severity_assessment.override_reason,
        }
        if c.severity_assessment
        else None,
        "mitigation_plan": {
            "id": c.mitigation_plan.id,
            "required_materials": c.mitigation_plan.required_materials,
            "required_equipment": c.mitigation_plan.required_equipment,
            "recommended_workers_count": c.mitigation_plan.recommended_workers_count,
            "recommended_vehicle_type": c.mitigation_plan.recommended_vehicle_type,
            "estimated_cost": c.mitigation_plan.estimated_cost,
            "expected_completion_hours": c.mitigation_plan.expected_completion_hours,
            "safety_measures": c.mitigation_plan.safety_measures,
            "optimized_route_summary": c.mitigation_plan.optimized_route_summary,
            "status": c.mitigation_plan.status,
        }
        if c.mitigation_plan
        else None,
        "feedback": {
            "rating": c.feedback.rating,
            "comment": c.feedback.comment,
        }
        if c.feedback
        else None,
    }
    if include_private_citizen_info and c.citizen:
        data["citizen_summary"] = {"full_name": c.citizen.full_name, "city": c.citizen.city, "email": c.citizen.email}
    return data


@router.post("/preview-classification")
def preview_classification(
    title: str = Form(...),
    description: str = Form(...),
    category: Optional[str] = Form(None),
    module_metadata: str = Form("{}"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Live helper for Citizen Dashboard to show auto-detected category, severity, and responsible department."""
    try:
        meta = json.loads(module_metadata or "{}")
    except Exception:
        meta = {}
    pred_cat, dept_code, conf, joint = classify_complaint_category_and_department(title, description, category, None)
    dept = db.query(Department).filter(Department.code == dept_code).first()
    sev = compute_severity_assessment(pred_cat, description, meta)
    return {
        "predicted_category": pred_cat,
        "department_code": dept_code,
        "department_name": dept.name if dept else dept_code,
        "classification_confidence": conf,
        "joint_department_codes": joint,
        "estimated_severity": sev["severity_level"],
        "estimated_priority_score": sev["computed_score"],
        "is_critical_hazard": sev["is_critical_hazard"],
        "escalation_reason": sev["escalation_reason"],
    }


@router.post("")
async def create_complaint(
    title: str = Form(...),
    description: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    category: Optional[str] = Form(None),
    voice_transcript: Optional[str] = Form(None),
    language: str = Form("en"),
    citizen_gps_lat: Optional[float] = Form(None),
    citizen_gps_lng: Optional[float] = Form(None),
    location_accuracy_m: Optional[float] = Form(None),
    location_manually_corrected: bool = Form(False),
    city: str = Form("Hyderabad"),
    street_name: str = Form(""),
    approximate_address: str = Form(""),
    module_metadata: str = Form("{}"),
    image: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        meta = json.loads(module_metadata or "{}")
    except Exception:
        meta = {}

    raw_bytes: Optional[bytes] = None
    content_type = "image/jpeg"
    if image is not None:
        raw_bytes = await image.read()
        content_type = image.content_type or "image/jpeg"

    ward = resolve_ward_for_coordinates(db, latitude, longitude)
    geo = reverse_geocode_osm(latitude, longitude) if ward is None else {}
    resolved_city = ward.city if ward else (geo.get("city") or city or "")
    resolved_ward_name = ward.name if ward else (geo.get("locality") or geo.get("city") or "Custom GPS Area")
    resolved_street = street_name or geo.get("street_name") or ""
    resolved_addr = approximate_address or (f"{ward.name}, {ward.city}" if ward else geo.get("display_name") or f"{latitude}, {longitude}")
    tracking_code = f"QC-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}"

    complaint = Complaint(
        tracking_code=tracking_code,
        citizen_id=current_user.id,
        ward_id=ward.id if ward else None,
        ward_name=resolved_ward_name,
        city=resolved_city,
        category=category or "waste",
        title=title.strip(),
        description=description.strip(),
        voice_transcript=voice_transcript,
        language=language,
        latitude=latitude,
        longitude=longitude,
        citizen_gps_lat=citizen_gps_lat,
        citizen_gps_lng=citizen_gps_lng,
        location_accuracy_m=location_accuracy_m,
        location_manually_corrected=location_manually_corrected,
        street_name=resolved_street,
        approximate_address=resolved_addr,
        status=ComplaintStatus.UNDER_REVIEW.value,
        module_metadata=meta,
    )
    db.add(complaint)
    db.flush()

    try:
        ver = verify_complaint_evidence(
            db=db,
            complaint=complaint,
            raw_bytes=raw_bytes,
            content_type=content_type,
            qml_predictor=qml_verifier.predict,
            explicit_category=category,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    # Persist image if supplied
    if raw_bytes:
        ext = (image.filename.split(".")[-1] if image and image.filename and "." in image.filename else "jpg")
        file_path, file_url = save_image_bytes(raw_bytes, ext)
        img_meta = ver["image_meta"]
        db.add(
            ComplaintImage(
                complaint_id=complaint.id,
                evidence_stage="initial",
                file_path=file_path,
                file_url=file_url,
                mime_type=content_type,
                file_size_bytes=len(raw_bytes),
                sha256_hash=img_meta["sha256_hash"],
                perceptual_hash=img_meta["perceptual_hash"],
                width=img_meta["width"],
                height=img_meta["height"],
                exif_metadata=img_meta["exif"],
                uploaded_by_id=current_user.id,
            )
        )

    # Department assignment & joint routing
    pred_dept_code = ver["predicted_department_code"]
    dept = db.query(Department).filter(Department.code == pred_dept_code).first()
    joint_ids = [
        d.id
        for d in db.query(Department).filter(Department.code.in_(ver["joint_department_codes"])).all()
    ]
    complaint.category = ver["predicted_category"]
    complaint.department_id = dept.id if dept else None
    complaint.joint_department_ids = joint_ids
    complaint.classification_confidence = ver["classification_confidence"]
    complaint.needs_manual_routing = ver["classification_confidence"] < 0.55

    # Check nearby similar complaints (potholes / drainage clustering)
    nearby_count = 0
    for other in db.query(Complaint).filter(Complaint.category == complaint.category, Complaint.id != complaint.id).limit(100).all():
        if haversine_km(complaint.latitude, complaint.longitude, other.latitude, other.longitude) <= 0.3:
            nearby_count += 1

    sev = compute_severity_assessment(
        category=complaint.category,
        description=complaint.description,
        module_metadata=meta,
        hours_waiting=0.0,
        nearby_similar_count=nearby_count,
    )
    complaint.severity_level = sev["severity_level"]
    complaint.priority_score = sev["computed_score"]
    complaint.is_critical_hazard = sev["is_critical_hazard"]
    complaint.escalation_reason = sev["escalation_reason"]
    complaint.sla_deadline = datetime.now(timezone.utc) + timedelta(hours=dept.sla_hours if dept else 24)

    if sev["is_critical_hazard"]:
        complaint.status = ComplaintStatus.ESCALATED.value

    db.add(
        VerificationResult(
            complaint_id=complaint.id,
            recommended_status=ver["recommended_status"],
            confidence=ver["confidence"],
            quality_score=ver["quality_score"],
            exact_duplicate_of_id=ver["exact_duplicate_of_id"],
            perceptual_duplicate_of_id=ver["perceptual_duplicate_of_id"],
            manipulation_score=ver["manipulation_score"],
            location_consistency_score=ver["location_consistency_score"],
            detected_inconsistencies=ver["detected_inconsistencies"],
            predicted_category=ver["predicted_category"],
            predicted_department_code=pred_dept_code,
            qml_label=ver["qml_label"],
            qml_confidence=ver["qml_confidence"],
            classical_vs_qml_details=ver["classical_vs_qml_details"],
        )
    )
    db.add(
        SeverityAssessment(
            complaint_id=complaint.id,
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
    db.commit()
    db.refresh(complaint)

    # Notify citizen
    msg = f"Complaint {complaint.tracking_code} routed to {dept.name if dept else 'Municipal Routing Officer'} ({complaint.severity_level} severity)."
    if complaint.is_critical_hazard:
        msg += f" CRITICAL ESCALATION: {complaint.escalation_reason}"
    create_notification(db, current_user.id, "Complaint Submitted", msg, related_complaint_id=complaint.id)
    send_complaint_status_email(db, complaint, notes=msg)
    log_audit(db, current_user, "complaint_created", "complaint", complaint.id, {"tracking_code": complaint.tracking_code, "category": complaint.category})

    return serialize_complaint(complaint)


@router.get("/my")
def get_my_complaints(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(Complaint).filter(Complaint.citizen_id == current_user.id).order_by(Complaint.created_at.desc()).all()
    return [serialize_complaint(c) for c in items]


@router.get("/nearby")
def get_nearby_complaints(
    lat: float,
    lng: float,
    radius_km: float = 5.0,
    ward_id: Optional[int] = None,
    include_synthetic: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns real civic issues strictly scoped to the selected exact location/ward (excludes dummy data by default)."""
    target_ward_id = ward_id
    if target_ward_id is None:
        resolved_ward = resolve_ward_for_coordinates(db, lat, lng)
        if resolved_ward:
            target_ward_id = resolved_ward.id

    q = db.query(Complaint)
    if not include_synthetic:
        q = q.filter(Complaint.is_synthetic == False)
    if target_ward_id is not None:
        q = q.filter(Complaint.ward_id == target_ward_id)
    items = q.order_by(Complaint.created_at.desc()).limit(250).all()
    nearby = []
    for c in items:
        dist = haversine_km(lat, lng, c.latitude, c.longitude)
        if target_ward_id is not None or dist <= radius_km:
            serialized = serialize_complaint(c, include_private_citizen_info=False)
            serialized["distance_km"] = round(dist, 2)
            serialized.pop("citizen_id", None)
            nearby.append(serialized)
    return sorted(nearby, key=lambda x: x["distance_km"])[:60]


@router.get("/{complaint_id}")
def get_complaint_detail(complaint_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if current_user.role == UserRole.CITIZEN.value and c.citizen_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access restricted to your own complaints")
    if current_user.role in (UserRole.DEPARTMENT_ADMIN.value, UserRole.INSPECTION_OFFICER.value, UserRole.FIELD_WORKER.value):
        if current_user.department_id and c.department_id and current_user.department_id != c.department_id:
            raise HTTPException(status_code=403, detail="Cross-department complaint access denied")
    return serialize_complaint(c, include_private_citizen_info=(current_user.role != UserRole.CITIZEN.value))


@router.post("/{complaint_id}/evidence")
async def add_additional_evidence(
    complaint_id: int,
    note: str = Form(""),
    image: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if current_user.role == UserRole.CITIZEN.value and c.citizen_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    if current_user.role != UserRole.CITIZEN.value and current_user.role != UserRole.SUPER_ADMIN.value:
        if current_user.department_id and c.department_id and current_user.department_id != c.department_id:
            raise HTTPException(status_code=403, detail="Cross-department evidence access denied")

    if image is not None:
        raw_bytes = await image.read()
        content_type = image.content_type or "image/jpeg"
        try:
            ver = verify_complaint_evidence(db, c, raw_bytes, content_type, qml_verifier.predict)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        ext = image.filename.split(".")[-1] if image.filename and "." in image.filename else "jpg"
        path, url = save_image_bytes(raw_bytes, ext)
        db.add(
            ComplaintImage(
                complaint_id=c.id,
                evidence_stage="additional",
                file_path=path,
                file_url=url,
                mime_type=content_type,
                file_size_bytes=len(raw_bytes),
                sha256_hash=ver["image_meta"]["sha256_hash"],
                perceptual_hash=ver["image_meta"]["perceptual_hash"],
                width=ver["image_meta"]["width"],
                height=ver["image_meta"]["height"],
                exif_metadata=ver["image_meta"]["exif"],
                uploaded_by_id=current_user.id,
            )
        )
        if c.verification:
            c.verification.recommended_status = ver["recommended_status"]
            c.verification.confidence = ver["confidence"]
            c.verification.quality_score = ver["quality_score"]

    if note:
        c.description = f"{c.description}\n[Additional Citizen Note]: {note.strip()}"
    c.status = ComplaintStatus.UNDER_REVIEW.value
    db.commit()
    send_complaint_status_email(db, c, notes="Additional evidence received; complaint moved back to Under Review.")
    log_audit(db, current_user, "additional_evidence_uploaded", "complaint", c.id)
    return serialize_complaint(c)


@router.post("/{complaint_id}/reconsider")
def request_reconsideration(
    complaint_id: int,
    payload: ReconsiderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id, Complaint.citizen_id == current_user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if c.status not in (ComplaintStatus.REJECTED.value, ComplaintStatus.DUPLICATE.value, ComplaintStatus.CLOSED.value):
        raise HTTPException(status_code=400, detail="Reconsideration applies to Rejected, Duplicate, or Closed complaints")
    c.status = ComplaintStatus.REOPENED.value
    c.reconsideration_note = payload.note
    db.commit()
    send_complaint_status_email(db, c, notes=f"Reconsideration requested: {payload.note}")
    log_audit(db, current_user, "complaint_reopened", "complaint", c.id, {"note": payload.note})
    return serialize_complaint(c)


@router.post("/{complaint_id}/feedback")
def submit_feedback(
    complaint_id: int,
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id, Complaint.citizen_id == current_user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if c.status not in (ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value):
        raise HTTPException(status_code=400, detail="Feedback can only be submitted after resolution")
    existing = db.query(Feedback).filter(Feedback.complaint_id == c.id).first()
    if existing:
        existing.rating = payload.rating
        existing.comment = payload.comment
    else:
        db.add(Feedback(complaint_id=c.id, citizen_id=current_user.id, rating=payload.rating, comment=payload.comment))
    c.status = ComplaintStatus.CLOSED.value
    db.commit()
    send_complaint_status_email(db, c, notes=f"Citizen feedback ({payload.rating}/5) recorded and complaint closed.")
    log_audit(db, current_user, "feedback_submitted", "complaint", c.id, {"rating": payload.rating})
    return {"message": "Thank you for your feedback", "complaint": serialize_complaint(c)}
