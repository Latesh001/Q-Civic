from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Form, HTTPException

from ..auth import check_rate_limit, get_current_user, log_audit, require_roles
from ..database import Session, get_db
from ..models import Assignment, Department, QuantumJob, Route, SensorTelemetry, User, UserRole, Vehicle, WasteBin, Worker
from ..schemas import IoTTelemetryPayload
from ..services.gis_service import build_multi_stop_road_route, estimate_road_travel
from ..services.mqtt_iot_service import process_iot_telemetry, publish_mqtt_if_enabled
from ..services.notification_service import create_notification
from quantum_engine.service import run_qaoa_vehicle_routing_and_assignment, run_quantum_knapsack_experiment

router = APIRouter(prefix="/waste-iot", tags=["Q-Waste & IoT"], dependencies=[Depends(check_rate_limit)])


@router.get("/bins")
def list_waste_bins(
    overflowing_only: bool = False,
    ward_id: int | None = None,
    include_synthetic: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(WasteBin)
    if not include_synthetic:
        q = q.filter(WasteBin.is_synthetic == False)
    if ward_id is not None:
        q = q.filter(WasteBin.ward_id == ward_id)
    if overflowing_only:
        q = q.filter(WasteBin.fill_level_pct >= 85.0)
    bins = q.order_by(WasteBin.collection_priority.desc()).all()
    return [
        {
            "id": b.id,
            "bin_code": b.bin_code,
            "ward_id": b.ward_id,
            "location_name": b.location_name,
            "latitude": b.latitude,
            "longitude": b.longitude,
            "capacity_kg": b.capacity_kg,
            "fill_level_pct": b.fill_level_pct,
            "current_weight_kg": b.current_weight_kg,
            "waste_category": b.waste_category,
            "near_sensitive_site": b.near_sensitive_site,
            "collection_priority": b.collection_priority,
            "last_collected_at": b.last_collected_at.isoformat() if b.last_collected_at else None,
            "iot_device_id": b.iot_device_id,
            "status": b.status,
            "is_synthetic": b.is_synthetic,
        }
        for b in bins
    ]


@router.post("/bins")
def register_waste_bin(
    bin_code: str = Form(...),
    location_name: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    capacity_kg: float = Form(250.0),
    waste_category: str = Form("mixed"),
    fill_level_pct: float = Form(50.0),
    near_sensitive_site: str | None = Form(None),
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.query(WasteBin).filter(WasteBin.bin_code == bin_code.strip()).first():
        raise HTTPException(status_code=400, detail="Bin code already exists")
    wb = WasteBin(
        bin_code=bin_code.strip(),
        location_name=location_name.strip(),
        latitude=latitude,
        longitude=longitude,
        capacity_kg=capacity_kg,
        fill_level_pct=fill_level_pct,
        current_weight_kg=round(capacity_kg * (fill_level_pct / 100.0), 1),
        waste_category=waste_category,
        near_sensitive_site=near_sensitive_site or None,
        collection_priority=round(min(100.0, fill_level_pct * 0.85), 1),
        iot_device_id=f"ESP32-{bin_code.strip()}",
        status="overflowing" if fill_level_pct >= 85.0 else "normal",
        is_synthetic=False,
    )
    db.add(wb)
    db.commit()
    db.refresh(wb)
    log_audit(db, current_user, "waste_bin_registered", "waste_bin", wb.id, {"bin_code": wb.bin_code})
    return {"id": wb.id, "bin_code": wb.bin_code, "status": wb.status}


@router.post("/telemetry")
def ingest_iot_telemetry(payload: IoTTelemetryPayload, db: Session = Depends(get_db)):
    """Ingests ESP32 ultrasonic + load cell readings (HTTP bridge or MQTT mirror)."""
    res = process_iot_telemetry(
        db=db,
        bin_code=payload.bin_code,
        device_id=payload.device_id,
        distance_cm=payload.distance_cm,
        weight_kg=payload.weight_kg,
        battery_pct=payload.battery_pct,
    )
    if not res:
        raise HTTPException(status_code=404, detail="Waste bin not found")
    publish_mqtt_if_enabled(res["mqtt_topic"], str(res))
    return res


@router.get("/telemetry/recent")
def get_recent_telemetry(limit: int = 30, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(SensorTelemetry).order_by(SensorTelemetry.id.desc()).limit(limit).all()
    return [
        {
            "id": t.id,
            "waste_bin_id": t.waste_bin_id,
            "device_id": t.device_id,
            "distance_cm": t.distance_cm,
            "weight_kg": t.weight_kg,
            "fill_level_pct": t.fill_level_pct,
            "battery_pct": t.battery_pct,
            "mqtt_topic": t.mqtt_topic,
            "recorded_at": t.recorded_at.isoformat() if t.recorded_at else None,
        }
        for t in items
    ]


@router.post("/dispatch-quantum")
def dispatch_waste_collection_quantum(
    max_bins: int = 4,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Executes Q-Waste quantum dispatch:
      1) Selects top overflowing/high-priority bins via Quantum Knapsack respecting vehicle capacity.
      2) Optimizes vehicle assignment and collection route via QAOA using road-network travel times.
      3) Creates Route + Assignment records for drivers.
    """
    san_dept = db.query(Department).filter(Department.code == "sanitation").first()
    if not san_dept:
        raise HTTPException(status_code=404, detail="Sanitation department missing")

    bins = (
        db.query(WasteBin)
        .filter(WasteBin.fill_level_pct >= 65.0)
        .order_by(WasteBin.collection_priority.desc())
        .limit(8)
        .all()
    )
    if not bins:
        bins = db.query(WasteBin).order_by(WasteBin.collection_priority.desc()).limit(4).all()
    if not bins:
        raise HTTPException(status_code=400, detail="No waste bins registered yet. Register smart waste bins first.")

    vehicles = db.query(Vehicle).filter(Vehicle.department_id == san_dept.id, Vehicle.is_available == True).all()
    if not vehicles:
        raise HTTPException(status_code=400, detail="No available sanitation vehicles")

    # 1. Quantum Knapsack to select bins within primary vehicle capacity
    primary_v = vehicles[0]
    knapsack_items = [
        {
            "id": b.id,
            "bin_code": b.bin_code,
            "label": b.location_name,
            "value": b.collection_priority,
            "weight": max(10.0, b.current_weight_kg),
            "lat": b.latitude,
            "lng": b.longitude,
        }
        for b in bins
    ]
    knapsack_res = run_quantum_knapsack_experiment(
        items=knapsack_items,
        capacity=int(primary_v.remaining_capacity_kg),
        shots=256,
    )
    selected_bins = knapsack_res["solution_decoded"]["selected_items"][:max_bins] or knapsack_items[:max_bins]

    # 2. QAOA routing & vehicle assignment
    stops = [
        {
            "id": sb["id"],
            "label": sb["bin_code"],
            "lat": sb["lat"],
            "lng": sb["lng"],
            "load_kg": sb["weight"],
            "priority_score": sb["value"],
        }
        for sb in selected_bins
    ]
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
    qaoa_res = run_qaoa_vehicle_routing_and_assignment(stops=stops, vehicles=veh_dicts, shots=256)

    qj = QuantumJob(
        job_type="qaoa_routing",
        department_code="sanitation",
        solver_used=qaoa_res["solver_used"],
        fallback_triggered=qaoa_res["fallback_triggered"],
        fallback_reason=qaoa_res["fallback_reason"],
        qubit_count=qaoa_res["qubit_count"],
        circuit_depth=qaoa_res["circuit_depth"],
        shots=qaoa_res["shots"],
        optimizer_iterations=qaoa_res["optimizer_iterations"],
        execution_time_ms=qaoa_res["execution_time_ms"],
        objective_value=qaoa_res["objective_value"],
        classical_baseline_value=qaoa_res["classical_baseline_value"],
        optimality_gap_pct=qaoa_res["optimality_gap_pct"],
        is_feasible=qaoa_res["is_feasible"],
        qubo_matrix=qaoa_res["qubo_matrix"],
        ising_hamiltonian=qaoa_res["ising_hamiltonian"],
        circuit_summary=qaoa_res["circuit_summary"],
        measurement_distribution=qaoa_res["measurement_distribution"],
        convergence_trace=qaoa_res["convergence_trace"],
        classical_comparison=qaoa_res["classical_comparison"],
        solution_decoded=qaoa_res["solution_decoded"],
        created_by_id=current_user.id,
    )
    db.add(qj)
    db.flush()

    driver = db.query(Worker).filter(Worker.department_id == san_dept.id, Worker.is_available == True).first()
    created_routes = []
    for vr in qaoa_res["solution_decoded"]["vehicle_routes"]:
        waypoints = [{"lat": vr["start_lat"], "lng": vr["start_lng"], "label": vr["registration_no"]}] + vr["ordered_stops"]
        # Add local authorized MRF / disposal facility endpoint relative to vehicle zone
        waypoints.append({"lat": round(vr["start_lat"] + 0.012, 6), "lng": round(vr["start_lng"] + 0.015, 6), "label": "Authorized Recycling & MRF Facility"})
        road = build_multi_stop_road_route(waypoints)
        route_rec = Route(
            department_id=san_dept.id,
            vehicle_id=vr["vehicle_id"],
            quantum_job_id=qj.id,
            waypoints=waypoints,
            polyline=road["polyline"],
            total_distance_km=road["total_distance_km"],
            estimated_duration_min=road["estimated_duration_min"],
            estimated_fuel_liters=vr["estimated_fuel_liters"],
            estimated_cost=vr["estimated_cost"],
            routing_provider=road["provider"],
        )
        db.add(route_rec)
        db.flush()
        created_routes.append({"route_id": route_rec.id, **road, "vehicle": vr["registration_no"]})

        if driver:
            for st in vr["ordered_stops"]:
                wb = db.query(WasteBin).filter(WasteBin.id == st["id"]).first()
                if wb:
                    wb.status = "scheduled"
                db.add(
                    Assignment(
                        waste_bin_id=st["id"],
                        department_id=san_dept.id,
                        worker_id=driver.id,
                        vehicle_id=vr["vehicle_id"],
                        route_id=route_rec.id,
                        quantum_job_id=qj.id,
                        assigned_by_id=current_user.id,
                        priority_score=st["priority_score"],
                        equipment_list=["Hydraulic bin lifter", "PPE sanitation kit"],
                        notes=f"Q-Waste QAOA dispatch via {vr['registration_no']}",
                    )
                )

    if driver and driver.user_id:
        create_notification(
            db,
            driver.user_id,
            "Q-Waste Quantum Collection Route Assigned",
            f"Optimized {len(stops)}-bin collection route ready (Job #{qj.id}).",
        )
    db.commit()
    log_audit(db, current_user, "qwaste_quantum_dispatch", "quantum_job", qj.id)
    return {
        "quantum_job_id": qj.id,
        "knapsack_summary": {
            "solver_used": knapsack_res["solver_used"],
            "selected_count": len(selected_bins),
            "objective_value": knapsack_res["objective_value"],
        },
        "routing_summary": qaoa_res["solution_decoded"],
        "routes": created_routes,
    }
