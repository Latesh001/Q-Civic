import enum
from datetime import datetime, timezone
from pymongo import ASCENDING, DESCENDING

from .mongo_odm import MongoDocument, MongoField, relationship


def utcnow():
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    CITIZEN = "citizen"
    SUPER_ADMIN = "super_admin"
    DEPARTMENT_ADMIN = "department_admin"
    INSPECTION_OFFICER = "inspection_officer"
    FIELD_WORKER = "field_worker"


class ComplaintStatus(str, enum.Enum):
    SUBMITTED = "Submitted"
    UNDER_REVIEW = "Under Review"
    VERIFIED = "Verified"
    PRIORITIZED = "Prioritized"
    ASSIGNED = "Assigned"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"
    REJECTED = "Rejected"
    DUPLICATE = "Duplicate"
    AWAITING_EVIDENCE = "Awaiting Evidence"
    REOPENED = "Reopened"
    ESCALATED = "Escalated"


class VerificationLabel(str, enum.Enum):
    LIKELY_GENUINE = "Likely genuine"
    SUSPICIOUS = "Suspicious"
    DUPLICATE = "Duplicate"
    INSUFFICIENT_EVIDENCE = "Insufficient evidence"
    IRRELEVANT = "Irrelevant"


class SeverityLevel(str, enum.Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class Department(MongoDocument):
    __tablename__ = "departments"
    __indexes__ = [{"keys": [("code", ASCENDING)], "unique": True}]

    id = MongoField("id", default=None, nullable=False)
    code = MongoField("code", default="", nullable=False)
    name = MongoField("name", default="", nullable=False)
    description = MongoField("description", default="")
    sla_hours = MongoField("sla_hours", default=24)
    budget_allocated = MongoField("budget_allocated", default=500000.0)
    budget_used = MongoField("budget_used", default=0.0)
    is_active = MongoField("is_active", default=True)
    created_at = MongoField("created_at", default=utcnow)

    users = relationship("User", local_key="id", remote_key="department_id", uselist=True)
    workers = relationship("Worker", local_key="id", remote_key="department_id", uselist=True)
    vehicles = relationship("Vehicle", local_key="id", remote_key="department_id", uselist=True)
    equipment = relationship("Equipment", local_key="id", remote_key="department_id", uselist=True)
    complaints = relationship("Complaint", local_key="id", remote_key="department_id", uselist=True)


class Ward(MongoDocument):
    __tablename__ = "wards"
    __indexes__ = [{"keys": [("code", ASCENDING)], "unique": True}]

    id = MongoField("id", default=None, nullable=False)
    code = MongoField("code", default="", nullable=False)
    name = MongoField("name", default="", nullable=False)
    city = MongoField("city", default="Hyderabad")
    zone = MongoField("zone", default="Central")
    population = MongoField("population", default=25000)
    centroid_lat = MongoField("centroid_lat", default=17.3850)
    centroid_lng = MongoField("centroid_lng", default=78.4867)
    boundary_polygon = MongoField("boundary_polygon", default=list)
    is_synthetic = MongoField("is_synthetic", default=False)
    created_at = MongoField("created_at", default=utcnow)


class User(MongoDocument):
    __tablename__ = "users"
    __indexes__ = [
        {"keys": [("email", ASCENDING)], "unique": True},
        {"keys": [("mobile_number", ASCENDING)], "unique": True},
        {"keys": [("role", ASCENDING)]},
    ]
    __onupdate_fields__ = {"updated_at": utcnow}

    id = MongoField("id", default=None, nullable=False)
    full_name = MongoField("full_name", default="", nullable=False)
    email = MongoField("email", default="", nullable=False)
    mobile_number = MongoField("mobile_number", default="", nullable=False)
    password_hash = MongoField("password_hash", default="", nullable=False)
    role = MongoField("role", default=UserRole.CITIZEN.value)
    city = MongoField("city", default="Hyderabad")
    locality = MongoField("locality", default="")
    preferred_language = MongoField("preferred_language", default="en")
    department_id = MongoField("department_id", default=None)
    is_verified = MongoField("is_verified", default=False)
    is_approved = MongoField("is_approved", default=True)
    is_active = MongoField("is_active", default=True)
    is_synthetic = MongoField("is_synthetic", default=False)
    created_at = MongoField("created_at", default=utcnow)
    updated_at = MongoField("updated_at", default=utcnow)

    department = relationship("Department", local_key="department_id", remote_key="id", uselist=False)
    complaints = relationship("Complaint", local_key="id", remote_key="citizen_id", uselist=True)
    notifications = relationship("Notification", local_key="id", remote_key="user_id", uselist=True)


class OTPCode(MongoDocument):
    __tablename__ = "otp_codes"
    __indexes__ = [{"keys": [("target", ASCENDING), ("purpose", ASCENDING), ("used", ASCENDING)]}]

    id = MongoField("id", default=None, nullable=False)
    target = MongoField("target", default="", nullable=False)
    purpose = MongoField("purpose", default="register", nullable=False)
    code = MongoField("code", default="", nullable=False)
    expires_at = MongoField("expires_at", default=utcnow, nullable=False)
    used = MongoField("used", default=False)
    created_at = MongoField("created_at", default=utcnow)


class RefreshToken(MongoDocument):
    __tablename__ = "refresh_tokens"
    __indexes__ = [
        {"keys": [("token", ASCENDING)], "unique": True},
        {"keys": [("user_id", ASCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    user_id = MongoField("user_id", default=None, nullable=False)
    token = MongoField("token", default="", nullable=False)
    revoked = MongoField("revoked", default=False)
    expires_at = MongoField("expires_at", default=utcnow, nullable=False)
    created_at = MongoField("created_at", default=utcnow)


class Worker(MongoDocument):
    __tablename__ = "workers"
    __indexes__ = [
        {"keys": [("employee_code", ASCENDING)], "unique": True},
        {"keys": [("department_id", ASCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    user_id = MongoField("user_id", default=None)
    department_id = MongoField("department_id", default=None, nullable=False)
    ward_id = MongoField("ward_id", default=None)
    employee_code = MongoField("employee_code", default="", nullable=False)
    name = MongoField("name", default="", nullable=False)
    role_title = MongoField("role_title", default="technician")
    skills = MongoField("skills", default=list)
    shift = MongoField("shift", default="day")
    is_available = MongoField("is_available", default=True)
    max_daily_hours = MongoField("max_daily_hours", default=8.0)
    assigned_hours_today = MongoField("assigned_hours_today", default=0.0)
    hourly_cost = MongoField("hourly_cost", default=250.0)
    current_lat = MongoField("current_lat", default=17.3850)
    current_lng = MongoField("current_lng", default=78.4867)
    is_synthetic = MongoField("is_synthetic", default=False)

    department = relationship("Department", local_key="department_id", remote_key="id", uselist=False)
    assignments = relationship("Assignment", local_key="id", remote_key="worker_id", uselist=True)


class Vehicle(MongoDocument):
    __tablename__ = "vehicles"
    __indexes__ = [
        {"keys": [("registration_no", ASCENDING)], "unique": True},
        {"keys": [("department_id", ASCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    department_id = MongoField("department_id", default=None, nullable=False)
    ward_id = MongoField("ward_id", default=None)
    registration_no = MongoField("registration_no", default="", nullable=False)
    vehicle_type = MongoField("vehicle_type", default="", nullable=False)
    capacity_kg = MongoField("capacity_kg", default=2000.0)
    remaining_capacity_kg = MongoField("remaining_capacity_kg", default=2000.0)
    fuel_efficiency_km_per_l = MongoField("fuel_efficiency_km_per_l", default=6.0)
    cost_per_km = MongoField("cost_per_km", default=28.0)
    compatible_waste_types = MongoField("compatible_waste_types", default=list)
    is_available = MongoField("is_available", default=True)
    current_lat = MongoField("current_lat", default=17.3850)
    current_lng = MongoField("current_lng", default=78.4867)
    driver_worker_id = MongoField("driver_worker_id", default=None)
    is_synthetic = MongoField("is_synthetic", default=False)

    department = relationship("Department", local_key="department_id", remote_key="id", uselist=False)


class Equipment(MongoDocument):
    __tablename__ = "equipment"
    __indexes__ = [{"keys": [("department_id", ASCENDING)]}]

    id = MongoField("id", default=None, nullable=False)
    department_id = MongoField("department_id", default=None, nullable=False)
    name = MongoField("name", default="", nullable=False)
    category = MongoField("category", default="", nullable=False)
    total_units = MongoField("total_units", default=5)
    available_units = MongoField("available_units", default=5)
    unit_cost = MongoField("unit_cost", default=500.0)
    is_synthetic = MongoField("is_synthetic", default=False)

    department = relationship("Department", local_key="department_id", remote_key="id", uselist=False)


class WasteBin(MongoDocument):
    __tablename__ = "waste_bins"
    __indexes__ = [{"keys": [("bin_code", ASCENDING)], "unique": True}]
    __onupdate_fields__ = {"updated_at": utcnow}

    id = MongoField("id", default=None, nullable=False)
    bin_code = MongoField("bin_code", default="", nullable=False)
    ward_id = MongoField("ward_id", default=None)
    location_name = MongoField("location_name", default="", nullable=False)
    latitude = MongoField("latitude", default=17.3850)
    longitude = MongoField("longitude", default=78.4867)
    capacity_kg = MongoField("capacity_kg", default=250.0)
    fill_level_pct = MongoField("fill_level_pct", default=35.0)
    current_weight_kg = MongoField("current_weight_kg", default=85.0)
    waste_category = MongoField("waste_category", default="mixed")
    near_sensitive_site = MongoField("near_sensitive_site", default=None)
    collection_priority = MongoField("collection_priority", default=40.0)
    last_collected_at = MongoField("last_collected_at", default=utcnow)
    iot_device_id = MongoField("iot_device_id", default=None)
    status = MongoField("status", default="normal")
    is_synthetic = MongoField("is_synthetic", default=False)
    updated_at = MongoField("updated_at", default=utcnow)


class SensorTelemetry(MongoDocument):
    __tablename__ = "sensor_telemetry"
    __indexes__ = [{"keys": [("waste_bin_id", ASCENDING)]}]

    id = MongoField("id", default=None, nullable=False)
    waste_bin_id = MongoField("waste_bin_id", default=None, nullable=False)
    device_id = MongoField("device_id", default="", nullable=False)
    distance_cm = MongoField("distance_cm", default=0.0)
    weight_kg = MongoField("weight_kg", default=0.0)
    fill_level_pct = MongoField("fill_level_pct", default=0.0)
    battery_pct = MongoField("battery_pct", default=95.0)
    mqtt_topic = MongoField("mqtt_topic", default="qcivic/waste/bins/telemetry")
    recorded_at = MongoField("recorded_at", default=utcnow)


class Complaint(MongoDocument):
    __tablename__ = "complaints"
    __indexes__ = [
        {"keys": [("tracking_code", ASCENDING)], "unique": True},
        {"keys": [("citizen_id", ASCENDING)]},
        {"keys": [("department_id", ASCENDING)]},
        {"keys": [("ward_id", ASCENDING)]},
        {"keys": [("status", ASCENDING)]},
        {"keys": [("created_at", DESCENDING)]},
    ]
    __onupdate_fields__ = {"updated_at": utcnow}

    id = MongoField("id", default=None, nullable=False)
    tracking_code = MongoField("tracking_code", default="", nullable=False)
    citizen_id = MongoField("citizen_id", default=None, nullable=False)
    department_id = MongoField("department_id", default=None)
    joint_department_ids = MongoField("joint_department_ids", default=list)
    ward_id = MongoField("ward_id", default=None)

    category = MongoField("category", default="waste", nullable=False)
    sub_category = MongoField("sub_category", default="")
    title = MongoField("title", default="", nullable=False)
    description = MongoField("description", default="", nullable=False)
    voice_transcript = MongoField("voice_transcript", default=None)
    language = MongoField("language", default="en")

    latitude = MongoField("latitude", default=0.0)
    longitude = MongoField("longitude", default=0.0)
    citizen_gps_lat = MongoField("citizen_gps_lat", default=None)
    citizen_gps_lng = MongoField("citizen_gps_lng", default=None)
    location_accuracy_m = MongoField("location_accuracy_m", default=None)
    location_manually_corrected = MongoField("location_manually_corrected", default=False)
    city = MongoField("city", default="Hyderabad")
    ward_name = MongoField("ward_name", default="")
    street_name = MongoField("street_name", default="")
    approximate_address = MongoField("approximate_address", default="")

    status = MongoField("status", default=ComplaintStatus.SUBMITTED.value)
    severity_level = MongoField("severity_level", default=SeverityLevel.MEDIUM.value)
    priority_score = MongoField("priority_score", default=50.0)
    classification_confidence = MongoField("classification_confidence", default=0.0)
    needs_manual_routing = MongoField("needs_manual_routing", default=False)
    is_critical_hazard = MongoField("is_critical_hazard", default=False)
    escalation_reason = MongoField("escalation_reason", default=None)
    rejection_reason = MongoField("rejection_reason", default=None)
    reconsideration_note = MongoField("reconsideration_note", default=None)
    sla_deadline = MongoField("sla_deadline", default=None)

    module_metadata = MongoField("module_metadata", default=dict)
    is_synthetic = MongoField("is_synthetic", default=False)

    created_at = MongoField("created_at", default=utcnow)
    updated_at = MongoField("updated_at", default=utcnow)
    resolved_at = MongoField("resolved_at", default=None)

    citizen = relationship("User", local_key="citizen_id", remote_key="id", uselist=False)
    department = relationship("Department", local_key="department_id", remote_key="id", uselist=False)
    images = relationship("ComplaintImage", local_key="id", remote_key="complaint_id", uselist=True)
    verification = relationship("VerificationResult", local_key="id", remote_key="complaint_id", uselist=False)
    severity_assessment = relationship("SeverityAssessment", local_key="id", remote_key="complaint_id", uselist=False)
    mitigation_plan = relationship("MitigationPlan", local_key="id", remote_key="complaint_id", uselist=False)
    assignments = relationship("Assignment", local_key="id", remote_key="complaint_id", uselist=True)
    feedback = relationship("Feedback", local_key="id", remote_key="complaint_id", uselist=False)


class ComplaintImage(MongoDocument):
    __tablename__ = "complaint_images"
    __indexes__ = [
        {"keys": [("complaint_id", ASCENDING)]},
        {"keys": [("sha256_hash", ASCENDING)]},
        {"keys": [("perceptual_hash", ASCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None, nullable=False)
    evidence_stage = MongoField("evidence_stage", default="initial")
    file_path = MongoField("file_path", default="", nullable=False)
    file_url = MongoField("file_url", default="", nullable=False)
    mime_type = MongoField("mime_type", default="", nullable=False)
    file_size_bytes = MongoField("file_size_bytes", default=0)
    sha256_hash = MongoField("sha256_hash", default="", nullable=False)
    perceptual_hash = MongoField("perceptual_hash", default="", nullable=False)
    width = MongoField("width", default=0)
    height = MongoField("height", default=0)
    exif_metadata = MongoField("exif_metadata", default=dict)
    uploaded_by_id = MongoField("uploaded_by_id", default=None)
    created_at = MongoField("created_at", default=utcnow)

    complaint = relationship("Complaint", local_key="complaint_id", remote_key="id", uselist=False)


class VerificationResult(MongoDocument):
    __tablename__ = "verification_results"
    __indexes__ = [{"keys": [("complaint_id", ASCENDING)], "unique": True}]

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None, nullable=False)
    recommended_status = MongoField("recommended_status", default="", nullable=False)
    confidence = MongoField("confidence", default=0.0)
    quality_score = MongoField("quality_score", default=0.0)
    exact_duplicate_of_id = MongoField("exact_duplicate_of_id", default=None)
    perceptual_duplicate_of_id = MongoField("perceptual_duplicate_of_id", default=None)
    manipulation_score = MongoField("manipulation_score", default=0.0)
    location_consistency_score = MongoField("location_consistency_score", default=1.0)
    detected_inconsistencies = MongoField("detected_inconsistencies", default=list)
    predicted_category = MongoField("predicted_category", default="")
    predicted_department_code = MongoField("predicted_department_code", default="")
    qml_label = MongoField("qml_label", default=None)
    qml_confidence = MongoField("qml_confidence", default=None)
    classical_vs_qml_details = MongoField("classical_vs_qml_details", default=dict)
    officer_decision = MongoField("officer_decision", default=None)
    officer_id = MongoField("officer_id", default=None)
    officer_notes = MongoField("officer_notes", default=None)
    verified_at = MongoField("verified_at", default=None)
    created_at = MongoField("created_at", default=utcnow)

    complaint = relationship("Complaint", local_key="complaint_id", remote_key="id", uselist=False)


class SeverityAssessment(MongoDocument):
    __tablename__ = "severity_assessments"
    __indexes__ = [{"keys": [("complaint_id", ASCENDING)], "unique": True}]
    __onupdate_fields__ = {"updated_at": utcnow}

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None, nullable=False)
    public_safety_risk = MongoField("public_safety_risk", default=0.0)
    public_health_risk = MongoField("public_health_risk", default=0.0)
    affected_people_score = MongoField("affected_people_score", default=0.0)
    traffic_exposure = MongoField("traffic_exposure", default=0.0)
    environmental_impact = MongoField("environmental_impact", default=0.0)
    infrastructure_damage = MongoField("infrastructure_damage", default=0.0)
    waiting_time_penalty = MongoField("waiting_time_penalty", default=0.0)
    inspection_adjustment = MongoField("inspection_adjustment", default=0.0)
    computed_score = MongoField("computed_score", default=0.0)
    severity_level = MongoField("severity_level", default="Medium")
    overridden_by_id = MongoField("overridden_by_id", default=None)
    override_reason = MongoField("override_reason", default=None)
    factor_breakdown = MongoField("factor_breakdown", default=dict)
    updated_at = MongoField("updated_at", default=utcnow)

    complaint = relationship("Complaint", local_key="complaint_id", remote_key="id", uselist=False)


class MitigationPlan(MongoDocument):
    __tablename__ = "mitigation_plans"
    __indexes__ = [{"keys": [("complaint_id", ASCENDING)], "unique": True}]

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None, nullable=False)
    required_materials = MongoField("required_materials", default=list)
    required_equipment = MongoField("required_equipment", default=list)
    recommended_workers_count = MongoField("recommended_workers_count", default=2)
    recommended_vehicle_type = MongoField("recommended_vehicle_type", default="")
    estimated_cost = MongoField("estimated_cost", default=0.0)
    expected_completion_hours = MongoField("expected_completion_hours", default=4.0)
    safety_measures = MongoField("safety_measures", default=list)
    optimized_route_summary = MongoField("optimized_route_summary", default=dict)
    approved_by_id = MongoField("approved_by_id", default=None)
    status = MongoField("status", default="proposed")
    created_at = MongoField("created_at", default=utcnow)

    complaint = relationship("Complaint", local_key="complaint_id", remote_key="id", uselist=False)


class QuantumJob(MongoDocument):
    __tablename__ = "quantum_jobs"
    __indexes__ = [
        {"keys": [("job_type", ASCENDING)]},
        {"keys": [("created_at", DESCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    job_type = MongoField("job_type", default="", nullable=False)
    department_code = MongoField("department_code", default=None)
    solver_used = MongoField("solver_used", default="", nullable=False)
    fallback_triggered = MongoField("fallback_triggered", default=False)
    fallback_reason = MongoField("fallback_reason", default=None)

    qubit_count = MongoField("qubit_count", default=0)
    circuit_depth = MongoField("circuit_depth", default=0)
    shots = MongoField("shots", default=0)
    optimizer_iterations = MongoField("optimizer_iterations", default=0)
    execution_time_ms = MongoField("execution_time_ms", default=0.0)
    objective_value = MongoField("objective_value", default=0.0)
    classical_baseline_value = MongoField("classical_baseline_value", default=0.0)
    optimality_gap_pct = MongoField("optimality_gap_pct", default=0.0)
    is_feasible = MongoField("is_feasible", default=True)

    qubo_matrix = MongoField("qubo_matrix", default=list)
    ising_hamiltonian = MongoField("ising_hamiltonian", default=dict)
    circuit_summary = MongoField("circuit_summary", default=dict)
    measurement_distribution = MongoField("measurement_distribution", default=dict)
    convergence_trace = MongoField("convergence_trace", default=list)
    classical_comparison = MongoField("classical_comparison", default=dict)
    problem_metadata = MongoField("problem_metadata", default=dict)
    solution_decoded = MongoField("solution_decoded", default=dict)

    created_by_id = MongoField("created_by_id", default=None)
    created_at = MongoField("created_at", default=utcnow)


class Route(MongoDocument):
    __tablename__ = "routes"
    __indexes__ = [{"keys": [("department_id", ASCENDING)]}]

    id = MongoField("id", default=None, nullable=False)
    department_id = MongoField("department_id", default=None, nullable=False)
    vehicle_id = MongoField("vehicle_id", default=None)
    quantum_job_id = MongoField("quantum_job_id", default=None)
    waypoints = MongoField("waypoints", default=list)
    polyline = MongoField("polyline", default=list)
    total_distance_km = MongoField("total_distance_km", default=0.0)
    estimated_duration_min = MongoField("estimated_duration_min", default=0.0)
    estimated_fuel_liters = MongoField("estimated_fuel_liters", default=0.0)
    estimated_cost = MongoField("estimated_cost", default=0.0)
    routing_provider = MongoField("routing_provider", default="osrm_road_network")
    created_at = MongoField("created_at", default=utcnow)


class Assignment(MongoDocument):
    __tablename__ = "assignments"
    __indexes__ = [
        {"keys": [("complaint_id", ASCENDING)]},
        {"keys": [("worker_id", ASCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None)
    waste_bin_id = MongoField("waste_bin_id", default=None)
    department_id = MongoField("department_id", default=None, nullable=False)
    worker_id = MongoField("worker_id", default=None, nullable=False)
    vehicle_id = MongoField("vehicle_id", default=None)
    route_id = MongoField("route_id", default=None)
    quantum_job_id = MongoField("quantum_job_id", default=None)
    assigned_by_id = MongoField("assigned_by_id", default=None)

    priority_score = MongoField("priority_score", default=50.0)
    status = MongoField("status", default="assigned")
    equipment_list = MongoField("equipment_list", default=list)
    notes = MongoField("notes", default="")
    due_at = MongoField("due_at", default=None)
    completed_at = MongoField("completed_at", default=None)
    created_at = MongoField("created_at", default=utcnow)

    complaint = relationship("Complaint", local_key="complaint_id", remote_key="id", uselist=False)
    worker = relationship("Worker", local_key="worker_id", remote_key="id", uselist=False)


class Notification(MongoDocument):
    __tablename__ = "notifications"
    __indexes__ = [{"keys": [("user_id", ASCENDING), ("created_at", DESCENDING)]}]

    id = MongoField("id", default=None, nullable=False)
    user_id = MongoField("user_id", default=None, nullable=False)
    title = MongoField("title", default="", nullable=False)
    message = MongoField("message", default="", nullable=False)
    channel = MongoField("channel", default="in_app")
    related_complaint_id = MongoField("related_complaint_id", default=None)
    is_read = MongoField("is_read", default=False)
    created_at = MongoField("created_at", default=utcnow)

    user = relationship("User", local_key="user_id", remote_key="id", uselist=False)


class EmailDispatchLog(MongoDocument):
    __tablename__ = "email_dispatch_logs"
    __indexes__ = [
        {"keys": [("complaint_id", ASCENDING)]},
        {"keys": [("recipient_user_id", ASCENDING)]},
        {"keys": [("recipient_email", ASCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None, nullable=False)
    recipient_user_id = MongoField("recipient_user_id", default=None, nullable=False)
    recipient_email = MongoField("recipient_email", default="", nullable=False)
    complaint_status = MongoField("complaint_status", default="", nullable=False)
    subject = MongoField("subject", default="", nullable=False)
    body = MongoField("body", default="", nullable=False)
    delivery_mode = MongoField("delivery_mode", default="dev_outbox_recorded")
    sent_at = MongoField("sent_at", default=utcnow)


class Feedback(MongoDocument):
    __tablename__ = "feedback"
    __indexes__ = [{"keys": [("complaint_id", ASCENDING)], "unique": True}]

    id = MongoField("id", default=None, nullable=False)
    complaint_id = MongoField("complaint_id", default=None, nullable=False)
    citizen_id = MongoField("citizen_id", default=None, nullable=False)
    rating = MongoField("rating", default=5)
    comment = MongoField("comment", default="")
    created_at = MongoField("created_at", default=utcnow)

    complaint = relationship("Complaint", local_key="complaint_id", remote_key="id", uselist=False)


class AuditLog(MongoDocument):
    __tablename__ = "audit_logs"
    __indexes__ = [
        {"keys": [("action", ASCENDING)]},
        {"keys": [("created_at", DESCENDING)]},
    ]

    id = MongoField("id", default=None, nullable=False)
    actor_id = MongoField("actor_id", default=None)
    actor_role = MongoField("actor_role", default=None)
    action = MongoField("action", default="", nullable=False)
    entity_type = MongoField("entity_type", default="", nullable=False)
    entity_id = MongoField("entity_id", default="", nullable=False)
    details = MongoField("details", default=dict)
    created_at = MongoField("created_at", default=utcnow)
