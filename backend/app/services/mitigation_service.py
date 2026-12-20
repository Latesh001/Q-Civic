"""Generates structured departmental mitigation plans for verified complaints."""
from typing import Any, Dict, List

from ..models import Complaint


def generate_mitigation_plan(complaint: Complaint, road_route: Dict[str, Any] | None = None) -> Dict[str, Any]:
    cat = complaint.category
    sev = complaint.severity_level
    meta = complaint.module_metadata or {}

    if cat == "pothole":
        size = str(meta.get("damage_extent", "moderate")).lower()
        materials = ["Cold-mix asphalt (150 kg)" if size == "small" else "Hot-mix bitumen aggregate (450 kg)", "Tack coat emulsion", "Crushed stone base"]
        equipment = ["Plate compactor", "Bitumen sprayer", "Safety cones & reflective barriers"]
        vehicle_type = "pothole_patcher"
        workers = 3 if sev in ("High", "Critical") else 2
        cost = 8500.0 if size != "large" else 22000.0
        hours = 3.0 if size != "large" else 6.5
        safety = ["Deploy 50m advance warning cones", "High-visibility vests & flagman", "Temporary lane diversion if central lane"]
    elif cat == "waste":
        materials = ["Heavy-duty bio-degradable liners", "Disinfectant lime powder (10 kg)"]
        equipment = ["Hydraulic bin lifter", "PPE sanitation kit", "Broom & shovel set"]
        vehicle_type = "compactor_truck"
        workers = 2
        cost = 3200.0
        hours = 2.0
        safety = ["Gloves, masks & boots required", "Sanitize bin perimeter post-pickup", "Route to authorized MRF/recycling facility"]
    elif cat == "drainage":
        materials = ["Desilting bags", "Chlorine/disinfectant granules", "Replacement precast manhole cover (if damaged)"]
        equipment = ["High-pressure jetting hose", "Vacuum suction unit", "Gas detector", "Submersible dewatering pump"]
        vehicle_type = "jetting_suction"
        workers = 4
        cost = 14500.0 if sev in ("High", "Critical") else 7800.0
        hours = 5.0
        safety = ["Mandatory H2S/methane gas check before manhole access", "No unauthorized manual entry", "Barricade open drains"]
    elif cat == "water":
        materials = ["HDPE/DI pipe repair sleeve", "Rubber gasket & clamps", "Chlorine testing reagent kit"]
        equipment = ["Pipe cutter & wrench set", "Dewatering pump", "Portable turbidity & chlorine meter"]
        vehicle_type = "water_tanker" if "shortage" in complaint.description.lower() else "maintenance_van"
        workers = 3
        cost = 11200.0
        hours = 4.5
        safety = ["Isolate upstream sluice valve", "Issue boil-water advisory if contamination suspected", "Conduct lab water quality test before restoring supply"]
    elif cat == "animal_welfare":
        materials = ["Sterile first-aid & antiseptic kit", "Humane capture net & padded carrier", "Clean hydration water"]
        equipment = ["Animal ambulance stretcher", "Catch pole (padded)", "Protective bite-resistant gloves"]
        vehicle_type = "animal_ambulance"
        workers = 2
        cost = 4000.0
        hours = 2.0
        safety = ["Strict humane ABC/AWBI-compliant handling", "Transport injured animals to authorized veterinary shelter", "Advise citizen to seek immediate PEP medical care for bites"]
    else:  # tree
        materials = ["Wound sealant for pruned limbs", "Warning tape & barriers"]
        equipment = ["Chainsaw", "Hydraulic aerial ladder / crane", "Rigging ropes", "Wood chipper"]
        vehicle_type = "tree_crane"
        workers = 4
        cost = 13000.0
        hours = 4.0
        safety = ["Coordinate power cut with electricity utility if near live lines", "Cordon 20m drop zone", "Clear pedestrian footpath debris"]

    return {
        "required_materials": materials,
        "required_equipment": equipment,
        "recommended_workers_count": workers,
        "recommended_vehicle_type": vehicle_type,
        "estimated_cost": cost,
        "expected_completion_hours": hours,
        "safety_measures": safety,
        "optimized_route_summary": road_route or {"note": "Run QAOA dispatch optimization to lock multi-stop route"},
    }
