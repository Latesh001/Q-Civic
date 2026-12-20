from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class CitizenRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    mobile_number: str = Field(..., min_length=8, max_length=20)
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)
    role: str = Field(default="citizen", pattern="^(citizen|department_admin|inspection_officer|field_worker|super_admin)$")
    department_code: Optional[str] = None
    city: str = Field(default="", max_length=100)
    locality: str = Field(default="", max_length=120)
    preferred_language: str = Field(default="en", pattern="^(en|te|hi)$")
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


class OTPLoginRequest(BaseModel):
    target: str


class OTPLoginVerifyRequest(BaseModel):
    target: str
    code: str = Field(..., min_length=4, max_length=12)


class VerifyOTPRequest(BaseModel):
    target: str
    code: str = Field(..., min_length=4, max_length=12)
    purpose: str = "register"


class ResendOTPRequest(BaseModel):
    target: str
    purpose: str = "register"


class LoginRequest(BaseModel):
    identifier: str  # email or mobile
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class PasswordResetRequest(BaseModel):
    target: str


class PasswordResetConfirmRequest(BaseModel):
    target: str
    code: str
    new_password: str = Field(..., min_length=6, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    city: Optional[str] = None
    locality: Optional[str] = None
    preferred_language: Optional[str] = None


class StaffCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    mobile_number: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(..., pattern="^(department_admin|inspection_officer|field_worker)$")
    department_id: int
    city: str = "Hyderabad"
    locality: str = ""
    role_title: Optional[str] = None
    skills: List[str] = []
    current_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    current_lng: Optional[float] = Field(default=None, ge=-180, le=180)


class ComplaintCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=180)
    description: str = Field(..., min_length=5)
    voice_transcript: Optional[str] = None
    language: str = Field(default="en", pattern="^(en|te|hi)$")
    category: Optional[str] = None
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    citizen_gps_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    citizen_gps_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    location_accuracy_m: Optional[float] = None
    location_manually_corrected: bool = False
    city: str = "Hyderabad"
    street_name: str = ""
    approximate_address: str = ""
    module_metadata: Dict[str, Any] = Field(default_factory=dict)


class OfficerVerificationRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected|needs_evidence|duplicate)$")
    notes: str = ""
    rejection_reason: Optional[str] = None
    confirmed_department_id: Optional[int] = None
    joint_department_ids: Optional[List[int]] = None
    inspection_adjustment: float = Field(default=0.0, ge=-25.0, le=25.0)
    override_severity_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    override_reason: Optional[str] = None
    module_metadata_updates: Dict[str, Any] = Field(default_factory=dict)


class ReconsiderRequest(BaseModel):
    note: str = Field(..., min_length=5)


class FeedbackRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str = ""


class AssignmentCreateRequest(BaseModel):
    complaint_id: Optional[int] = None
    waste_bin_id: Optional[int] = None
    worker_id: int
    vehicle_id: Optional[int] = None
    equipment_list: List[str] = []
    notes: str = ""
    due_hours: float = 24.0
    allow_cross_sector: bool = False


class SpotResourcesMapRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(default=3.5, ge=0.3, le=30.0)
    department_code: Optional[str] = None
    include_all_sectors: bool = True


class AssignmentStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(accepted|in_progress|completed|rejected)$")
    notes: str = ""


class MitigationDecisionRequest(BaseModel):
    status: str = Field(..., pattern="^(approved|modified|rejected)$")
    estimated_cost: Optional[float] = None
    expected_completion_hours: Optional[float] = None
    safety_measures: Optional[List[str]] = None
    required_materials: Optional[List[str]] = None


class IoTTelemetryPayload(BaseModel):
    bin_code: str
    device_id: str = "ESP32-SIM"
    distance_cm: float = Field(..., ge=0, le=300)
    weight_kg: float = Field(..., ge=0, le=2000)
    battery_pct: float = Field(default=92.0, ge=0, le=100)


class QuantumOptimizeRequest(BaseModel):
    problem_type: str = Field(
        ...,
        pattern="^(qaoa_routing|quantum_knapsack|graph_partition|quantum_annealing|qml_classification|quantum_multi_dept_allocation|quantum_emergency_routing)$",
    )
    department_code: Optional[str] = None
    complaint_ids: Optional[List[int]] = None
    waste_bin_ids: Optional[List[int]] = None
    num_partitions: int = Field(default=2, ge=2, le=4)
    budget_limit: Optional[float] = None
    capacity_limit_kg: Optional[float] = None
    simulate_failure: bool = False
    shots: int = Field(default=512, ge=64, le=4096)


class QMLVerifySampleRequest(BaseModel):
    quality_score: float = Field(0.85, ge=0.0, le=1.0)
    manipulation_score: float = Field(0.08, ge=0.0, le=1.0)
    location_consistency: float = Field(0.95, ge=0.0, le=1.0)
    is_duplicate: bool = False
    text_confidence: float = Field(0.85, ge=0.0, le=1.0)


class WardCreateRequest(BaseModel):
    code: str
    name: str
    city: str = "Hyderabad"
    zone: str = "Central"
    population: int = 25000
    centroid_lat: float
    centroid_lng: float
    boundary_polygon: List[List[float]]


class DepartmentCreateRequest(BaseModel):
    code: str
    name: str
    description: str = ""
    sla_hours: int = 24
    budget_allocated: float = 500000.0


class VehicleCreateRequest(BaseModel):
    department_id: int
    ward_id: Optional[int] = None
    registration_no: str
    vehicle_type: str
    capacity_kg: float = 2000.0
    fuel_efficiency_km_per_l: float = 6.0
    cost_per_km: float = 28.0
    compatible_waste_types: List[str] = []
    current_lat: float = 17.3850
    current_lng: float = 78.4867


class SimulationStepRequest(BaseModel):
    new_complaints_count: int = Field(default=2, ge=0, le=10)
    overflow_bins_count: int = Field(default=3, ge=0, le=15)
    move_vehicles: bool = True
    toggle_worker_absences: int = Field(default=1, ge=0, le=5)
