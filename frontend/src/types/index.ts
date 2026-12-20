export type UserRole =
  | "citizen"
  | "super_admin"
  | "department_admin"
  | "inspection_officer"
  | "field_worker";

export interface User {
  id: number;
  full_name: string;
  email: string;
  mobile_number: string;
  role: UserRole;
  city: string;
  locality: string;
  preferred_language: "en" | "te" | "hi";
  department_id?: number | null;
  is_verified: boolean;
  is_approved: boolean;
  is_active: boolean;
  is_synthetic?: boolean;
}

export interface Department {
  id: number;
  code: string;
  name: string;
  description: string;
  sla_hours: number;
  budget_allocated: number;
  budget_used: number;
}

export interface Ward {
  id: number;
  code: string;
  name: string;
  city: string;
  zone: string;
  population: number;
  centroid_lat: number;
  centroid_lng: number;
  boundary_polygon: number[][];
}

export interface Complaint {
  id: number;
  tracking_code: string;
  citizen_id?: number;
  department_id?: number;
  department_code?: string;
  department_name?: string;
  joint_department_ids: number[];
  ward_id?: number;
  ward_name: string;
  category: string;
  title: string;
  description: string;
  voice_transcript?: string;
  language: string;
  latitude: number;
  longitude: number;
  city: string;
  street_name: string;
  approximate_address: string;
  status: string;
  severity_level: "Low" | "Medium" | "High" | "Critical";
  priority_score: number;
  classification_confidence: number;
  needs_manual_routing: boolean;
  is_critical_hazard: boolean;
  escalation_reason?: string;
  rejection_reason?: string;
  reconsideration_note?: string;
  sla_deadline?: string;
  module_metadata: Record<string, any>;
  is_synthetic: boolean;
  created_at: string;
  resolved_at?: string;
  distance_km?: number;
  images: Array<{
    id: number;
    evidence_stage: string;
    file_url: string;
    sha256_hash: string;
    perceptual_hash: string;
  }>;
  verification?: {
    recommended_status: string;
    confidence: number;
    quality_score: number;
    manipulation_score: number;
    location_consistency_score: number;
    detected_inconsistencies: string[];
    qml_label?: string;
    qml_confidence?: number;
    classical_vs_qml_details?: Record<string, any>;
    officer_decision?: string;
    officer_notes?: string;
  };
  severity_assessment?: {
    computed_score: number;
    severity_level: string;
    public_safety_risk: number;
    public_health_risk: number;
    affected_people_score: number;
    traffic_exposure: number;
    environmental_impact: number;
    infrastructure_damage: number;
    waiting_time_penalty: number;
    override_reason?: string;
  };
  mitigation_plan?: {
    id: number;
    required_materials: string[];
    required_equipment: string[];
    recommended_workers_count: number;
    recommended_vehicle_type: string;
    estimated_cost: number;
    expected_completion_hours: number;
    safety_measures: string[];
    optimized_route_summary?: Record<string, any>;
    status: string;
  };
  feedback?: {
    rating: number;
    comment: string;
  };
}

export interface WasteBin {
  id: number;
  bin_code: string;
  ward_id?: number;
  location_name: string;
  latitude: number;
  longitude: number;
  capacity_kg: number;
  fill_level_pct: number;
  current_weight_kg: number;
  waste_category: string;
  near_sensitive_site?: string;
  collection_priority: number;
  last_collected_at?: string;
  iot_device_id?: string;
  status: string;
  is_synthetic: boolean;
}

export interface QuantumJob {
  id: number;
  job_type: string;
  department_code?: string;
  solver_used: string;
  fallback_triggered: boolean;
  fallback_reason?: string;
  qubit_count: number;
  circuit_depth: number;
  shots: number;
  optimizer_iterations: number;
  execution_time_ms: number;
  objective_value: number;
  classical_baseline_value: number;
  optimality_gap_pct: number;
  is_feasible: boolean;
  qubo_matrix: number[][];
  ising_hamiltonian: {
    n_qubits?: number;
    offset?: number;
    linear_h?: number[];
    quadratic_J?: Array<{ i: number; j: number; weight: number }>;
  };
  circuit_summary: Record<string, any>;
  measurement_distribution: Array<{
    bitstring: string;
    count: number;
    probability: number;
    qubo_energy: number;
    feasible: boolean;
  }>;
  convergence_trace: Array<{ iteration: number; expected_energy: number }>;
  classical_comparison: Record<string, any>;
  solution_decoded: Record<string, any>;
  created_at: string;
}
