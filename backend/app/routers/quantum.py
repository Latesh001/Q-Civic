from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException

from ..auth import check_rate_limit, get_current_user, log_audit, require_roles
from ..config import settings
from ..database import Session, get_db
from ..models import Complaint, ComplaintStatus, Department, QuantumJob, User, UserRole, Vehicle, WasteBin, Worker
from ..schemas import QMLVerifySampleRequest, QuantumOptimizeRequest
from quantum_engine.qml_classifier import qml_verifier
from quantum_engine.service import (
    run_graph_partition_experiment,
    run_qaoa_vehicle_routing_and_assignment,
    run_qml_benchmark_experiment,
    run_quantum_emergency_routing,
    run_quantum_knapsack_experiment,
    run_quantum_multi_dept_allocation,
    run_worker_scheduling_experiment,
)

router = APIRouter(prefix="/quantum", tags=["Quantum Engine & Research"], dependencies=[Depends(check_rate_limit)])


def serialize_quantum_job(qj: QuantumJob) -> dict:
    return {
        "id": qj.id,
        "job_type": qj.job_type,
        "department_code": qj.department_code,
        "solver_used": qj.solver_used,
        "fallback_triggered": qj.fallback_triggered,
        "fallback_reason": qj.fallback_reason,
        "qubit_count": qj.qubit_count,
        "circuit_depth": qj.circuit_depth,
        "shots": qj.shots,
        "optimizer_iterations": qj.optimizer_iterations,
        "execution_time_ms": qj.execution_time_ms,
        "objective_value": qj.objective_value,
        "classical_baseline_value": qj.classical_baseline_value,
        "optimality_gap_pct": qj.optimality_gap_pct,
        "is_feasible": qj.is_feasible,
        "qubo_matrix": qj.qubo_matrix,
        "ising_hamiltonian": qj.ising_hamiltonian,
        "circuit_summary": qj.circuit_summary,
        "measurement_distribution": qj.measurement_distribution,
        "convergence_trace": qj.convergence_trace,
        "classical_comparison": qj.classical_comparison,
        "solution_decoded": qj.solution_decoded,
        "created_at": qj.created_at.isoformat() if qj.created_at else None,
    }


@router.get("/jobs")
def list_quantum_jobs(limit: int = 30, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jobs = db.query(QuantumJob).order_by(QuantumJob.id.desc()).limit(limit).all()
    return [serialize_quantum_job(j) for j in jobs]


@router.get("/jobs/{job_id}")
def get_quantum_job(job_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = db.query(QuantumJob).filter(QuantumJob.id == job_id).first()
    if not j:
        raise HTTPException(status_code=404, detail="Quantum job not found")
    return serialize_quantum_job(j)


@router.post("/qml-verify-sample")
def test_qml_verification_sample(
    payload: QMLVerifySampleRequest,
    current_user: User = Depends(get_current_user),
):
    """Runs live Qiskit ZZFeatureMap Fidelity Quantum Kernel QSVC prediction vs Classical SVM & CNN-MLP."""
    return qml_verifier.predict(
        quality_score=payload.quality_score,
        manipulation_score=payload.manipulation_score,
        loc_consistency=payload.location_consistency,
        is_duplicate=payload.is_duplicate,
        text_conf=payload.text_confidence,
        img_features=None,
    )


@router.post("/optimize")
def execute_quantum_optimization(
    payload: QuantumOptimizeRequest,
    current_user: User = Depends(
        require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN, UserRole.INSPECTION_OFFICER)
    ),
    db: Session = Depends(get_db),
):
    dept = None
    if payload.department_code:
        dept = db.query(Department).filter(Department.code == payload.department_code).first()

    c_query = db.query(Complaint).filter(
        Complaint.status.notin_([ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value, ComplaintStatus.REJECTED.value])
    )
    if dept:
        c_query = c_query.filter(Complaint.department_id == dept.id)
    if payload.complaint_ids:
        c_query = c_query.filter(Complaint.id.in_(payload.complaint_ids))
    complaints = c_query.order_by(Complaint.priority_score.desc()).limit(12).all()

    v_query = db.query(Vehicle).filter(Vehicle.is_available == True)
    if dept:
        v_query = v_query.filter(Vehicle.department_id == dept.id)
    vehicles = v_query.all()
    if not vehicles:
        vehicles = db.query(Vehicle).filter(Vehicle.is_available == True).all()

    w_query = db.query(Worker).filter(Worker.is_available == True)
    if dept:
        w_query = w_query.filter(Worker.department_id == dept.id)
    workers = w_query.all()
    if not workers:
        workers = db.query(Worker).filter(Worker.is_available == True).all()

    if payload.problem_type == "qaoa_routing":
        stops = [
            {
                "id": c.id,
                "label": c.tracking_code,
                "lat": c.latitude,
                "lng": c.longitude,
                "load_kg": 120.0,
                "priority_score": c.priority_score,
            }
            for c in complaints
        ]
        if not stops:
            raise HTTPException(status_code=400, detail="No active real complaints found to route. Submit a civic complaint first.")
        if not vehicles:
            raise HTTPException(status_code=400, detail="No available vehicles registered. Register a municipal vehicle first.")
        veh_dicts = [
            {
                "id": v.id,
                "registration_no": v.registration_no,
                "lat": v.current_lat,
                "lng": v.current_lng,
                "remaining_capacity_kg": v.remaining_capacity_kg,
                "cost_per_km": v.cost_per_km,
                "fuel_efficiency_km_per_l": v.fuel_efficiency_km_per_l,
                "is_available": v.is_available,
            }
            for v in vehicles
        ]
        result = run_qaoa_vehicle_routing_and_assignment(
            stops=stops,
            vehicles=veh_dicts,
            shots=payload.shots,
            simulate_failure=payload.simulate_failure,
        )

    elif payload.problem_type == "quantum_knapsack":
        items = [
            {
                "id": c.id,
                "label": c.tracking_code,
                "title": c.title,
                "value": c.priority_score,
                "weight": int(c.mitigation_plan.estimated_cost / 500.0) if c.mitigation_plan else 15,
            }
            for c in complaints
        ]
        if not items:
            bins = db.query(WasteBin).order_by(WasteBin.collection_priority.desc()).limit(6).all()
            items = [
                {"id": b.id, "label": b.bin_code, "title": b.location_name, "value": b.collection_priority, "weight": int(max(10, b.current_weight_kg))}
                for b in bins
            ]
        if not items:
            raise HTTPException(status_code=400, detail="No active complaints or smart bins available for Quantum Knapsack.")
        cap = int(payload.capacity_limit_kg or payload.budget_limit or 120)
        result = run_quantum_knapsack_experiment(
            items=items,
            capacity=cap,
            shots=payload.shots,
            simulate_failure=payload.simulate_failure,
        )

    elif payload.problem_type == "graph_partition":
        nodes = [
            {"id": c.id, "label": c.tracking_code, "lat": c.latitude, "lng": c.longitude, "priority_score": c.priority_score}
            for c in complaints
        ]
        if len(nodes) < 2:
            bins = db.query(WasteBin).limit(8).all()
            nodes.extend({"id": b.id, "label": b.bin_code, "lat": b.latitude, "lng": b.longitude, "priority_score": b.collection_priority} for b in bins)
        if len(nodes) < 2:
            raise HTTPException(status_code=400, detail="Need at least 2 active complaints or waste bins for Graph Partitioning.")
        result = run_graph_partition_experiment(nodes=nodes, shots=payload.shots)

    elif payload.problem_type == "quantum_annealing":
        jobs = [
            {
                "id": c.id,
                "label": c.tracking_code,
                "department_id": c.department_id,
                "lat": c.latitude,
                "lng": c.longitude,
                "priority_score": c.priority_score,
                "duration_hours": c.mitigation_plan.expected_completion_hours if c.mitigation_plan else 2.5,
            }
            for c in complaints
        ]
        if not jobs or not workers:
            raise HTTPException(status_code=400, detail="Need at least 1 active complaint and 1 available worker/officer for Quantum Crew Scheduling.")
        worker_dicts = [
            {
                "id": w.id,
                "name": w.name,
                "department_id": w.department_id,
                "lat": w.current_lat,
                "lng": w.current_lng,
                "is_available": w.is_available,
                "remaining_hours": max(1.0, w.max_daily_hours - w.assigned_hours_today),
                "hourly_cost": w.hourly_cost,
            }
            for w in workers
        ]
        result = run_worker_scheduling_experiment(jobs=jobs, workers=worker_dicts, dwave_token=settings.DWAVE_API_TOKEN)

    elif payload.problem_type == "quantum_multi_dept_allocation":
        all_active = db.query(Complaint).filter(
            Complaint.status.notin_([ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value, ComplaintStatus.REJECTED.value])
        ).order_by(Complaint.priority_score.desc()).limit(8).all()
        if not all_active:
            raise HTTPException(status_code=400, detail="No active complaints available across departments for Joint Quantum Budget Allocation.")
        dept_map = {d.id: d.code for d in db.query(Department).all()}
        reqs = [
            {
                "id": c.id,
                "label": c.tracking_code,
                "department_code": dept_map.get(c.department_id, c.category),
                "priority_score": c.priority_score,
                "is_joint": bool(c.joint_department_ids),
                "estimated_cost": c.mitigation_plan.estimated_cost if c.mitigation_plan else 8000.0,
            }
            for c in all_active
        ]
        result = run_quantum_multi_dept_allocation(
            dept_requests=reqs,
            total_budget=payload.budget_limit or 25000.0,
            shots=payload.shots,
        )

    elif payload.problem_type == "quantum_emergency_routing":
        if not complaints:
            raise HTTPException(status_code=400, detail="No active hazards available for Quantum Emergency Prioritization.")
        now = datetime.now(timezone.utc)
        hazards = []
        for c in complaints[:6]:
            created = c.created_at.replace(tzinfo=timezone.utc) if c.created_at and c.created_at.tzinfo is None else (c.created_at or now)
            hrs = max(0.1, (now - created).total_seconds() / 3600.0)
            hazards.append(
                {
                    "id": c.id,
                    "label": c.tracking_code,
                    "title": c.title,
                    "lat": c.latitude,
                    "lng": c.longitude,
                    "priority_score": c.priority_score,
                    "waiting_hours": round(hrs, 2),
                }
            )
        result = run_quantum_emergency_routing(hazards=hazards, max_dispatch=min(3, len(hazards)), shots=payload.shots)

    else:  # qml_classification
        result = run_qml_benchmark_experiment()

    qj = QuantumJob(
        job_type=result["job_type"],
        department_code=payload.department_code,
        solver_used=result["solver_used"],
        fallback_triggered=result["fallback_triggered"],
        fallback_reason=result["fallback_reason"],
        qubit_count=result["qubit_count"],
        circuit_depth=result["circuit_depth"],
        shots=result["shots"],
        optimizer_iterations=result["optimizer_iterations"],
        execution_time_ms=result["execution_time_ms"],
        objective_value=result["objective_value"] or 0.0,
        classical_baseline_value=result["classical_baseline_value"] or 0.0,
        optimality_gap_pct=result["optimality_gap_pct"],
        is_feasible=result["is_feasible"],
        qubo_matrix=result["qubo_matrix"],
        ising_hamiltonian=result["ising_hamiltonian"],
        circuit_summary=result["circuit_summary"],
        measurement_distribution=result["measurement_distribution"],
        convergence_trace=result["convergence_trace"],
        classical_comparison=result["classical_comparison"],
        solution_decoded=result["solution_decoded"],
        created_by_id=current_user.id,
    )
    db.add(qj)
    db.commit()
    db.refresh(qj)
    log_audit(db, current_user, "quantum_optimization_executed", "quantum_job", qj.id, {"job_type": qj.job_type, "solver": qj.solver_used})
    return serialize_quantum_job(qj)
