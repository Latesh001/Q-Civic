"""Transparent 0-100 intelligent severity assessment & critical hazard escalation engine."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from ..models import Complaint, SeverityLevel


def compute_severity_assessment(
    category: str,
    description: str,
    module_metadata: Dict[str, Any],
    hours_waiting: float = 0.0,
    inspection_adjustment: float = 0.0,
    nearby_similar_count: int = 0,
) -> Dict[str, Any]:
    """
    Computes transparent severity score (0-100) and level (Low/Medium/High/Critical),
    plus immediate safety escalation checks for life-safety hazards.
    """
    desc = (description or "").lower()
    meta = module_metadata or {}

    # Base factor scores (each 0-100 before weighting)
    public_safety = 35.0
    public_health = 30.0
    affected_people = min(100.0, float(meta.get("affected_households", 5)) * 2.5)
    traffic_exposure = 30.0
    environmental_impact = 30.0
    infrastructure_damage = 35.0

    # Proximity multipliers (schools, hospitals, markets, junctions, drinking water)
    near_sensitive = str(meta.get("near_sensitive_site", "")).lower()
    if any(k in near_sensitive or k in desc for k in ("hospital", "school", "clinic", "drinking water", "market")):
        public_health += 25.0
        public_safety += 18.0
        affected_people = max(affected_people, 70.0)

    is_critical_hazard = False
    escalation_reasons: List[str] = []

    if category == "pothole":
        road_cat = str(meta.get("road_category", "residential")).lower()
        position = str(meta.get("pothole_position", "roadside")).lower()
        size = str(meta.get("damage_extent", "moderate")).lower()
        flooded = bool(meta.get("flooded_or_rain", False))

        if road_cat in ("highway", "main_road", "main road"):
            traffic_exposure += 40.0
        elif road_cat == "junction":
            traffic_exposure += 45.0
        if position in ("central_lane", "central traffic lane", "center"):
            public_safety += 35.0
            traffic_exposure += 20.0
        if size in ("large", "severe", "deep"):
            infrastructure_damage += 40.0
            public_safety += 20.0
        if flooded or "flood" in desc or "accident" in desc:
            public_safety += 25.0
        if nearby_similar_count >= 2:
            infrastructure_damage += 15.0
        if (road_cat in ("highway", "main_road") and position in ("central_lane", "center") and size in ("large", "severe")) or "accident" in desc:
            is_critical_hazard = True
            escalation_reasons.append("Critical road safety hazard on high-traffic lane")

    elif category == "waste":
        fill_pct = float(meta.get("fill_level_pct", 60.0))
        waste_type = str(meta.get("waste_category", "mixed")).lower()
        public_health += min(50.0, fill_pct * 0.5)
        environmental_impact += min(55.0, fill_pct * 0.55)
        if waste_type in ("hazardous", "biomedical", "chemical"):
            public_health += 35.0
            is_critical_hazard = True
            escalation_reasons.append("Hazardous/biomedical waste accumulation requires immediate containment")

    elif category == "drainage":
        flooding = bool(meta.get("flooding_present", False)) or "flood" in desc or "sewage" in desc
        near_water = bool(meta.get("near_drinking_water", False)) or "drinking" in desc
        public_health += 35.0
        environmental_impact += 35.0
        if flooding:
            public_safety += 35.0
            traffic_exposure += 30.0
            infrastructure_damage += 30.0
        if near_water or ("sewage" in desc and ("overflow" in desc or "household" in desc or "flood" in desc)):
            is_critical_hazard = True
            escalation_reasons.append("Serious sewage exposure / flooding risk near public or drinking water")

    elif category == "water":
        suspected_contamination = bool(meta.get("suspected_contamination", False)) or any(
            w in desc for w in ("contaminat", "dirty water", "sewage mix", "foul smell", "discolored")
        )
        water_loss = float(meta.get("estimated_water_loss_lph", 100.0))
        infrastructure_damage += min(50.0, water_loss / 20.0)
        public_health += 25.0
        if suspected_contamination:
            public_health = 95.0
            public_safety = max(public_safety, 85.0)
            is_critical_hazard = True
            escalation_reasons.append(
                "Suspected drinking water contamination escalated immediately for laboratory inspection and testing"
            )

    elif category == "animal_welfare":
        incident_type = str(meta.get("incident_type", "concern")).lower()
        bite = bool(meta.get("bite_incident", False)) or "bite" in desc or "attack" in desc
        injured = bool(meta.get("injured_animal", False)) or "injured" in desc or "bleeding" in desc
        if bite:
            public_safety = 92.0
            public_health = 88.0
            is_critical_hazard = True
            escalation_reasons.append("Animal bite incident: immediate medical guidance issued & rapid humane response dispatched")
        elif injured:
            public_health += 25.0
            environmental_impact += 20.0
        # Note: presence of a stray dog alone does not raise safety risk to critical
        elif "stray" in desc and not ("aggressive" in desc or "rabid" in desc):
            public_safety = 25.0

    elif category == "tree":
        tree_issue = str(meta.get("tree_issue_type", "")).lower()
        electrical = bool(meta.get("near_electrical_line", False)) or "electric" in desc or "wire" in desc or "transformer" in desc or tree_issue == "electrical_hazard"
        blocking_road = bool(meta.get("blocking_road", False)) or "fallen" in desc or "blocking road" in desc or tree_issue in ("fallen_roadside", "blocking_road")
        imminent = "collapse" in desc or "about to fall" in desc
        if blocking_road:
            traffic_exposure += 45.0
            public_safety += 35.0
            infrastructure_damage += 30.0
        if electrical or imminent:
            public_safety = 96.0
            infrastructure_damage = max(infrastructure_damage, 85.0)
            is_critical_hazard = True
            escalation_reasons.append("Tree hazard involving electrical infrastructure or imminent collapse escalated to emergency team")

    # Anti-neglect waiting-time penalty (prevents low-priority wards from permanent starvation)
    waiting_penalty = min(20.0, hours_waiting * 0.45)

    # Weighted composite
    raw_score = (
        0.24 * min(100.0, public_safety)
        + 0.20 * min(100.0, public_health)
        + 0.14 * min(100.0, affected_people)
        + 0.16 * min(100.0, traffic_exposure)
        + 0.12 * min(100.0, environmental_impact)
        + 0.14 * min(100.0, infrastructure_damage)
        + waiting_penalty
        + inspection_adjustment
    )
    if is_critical_hazard:
        raw_score = max(raw_score, 85.0)

    computed_score = round(max(0.0, min(100.0, raw_score)), 2)

    if computed_score >= 80.0:
        level = SeverityLevel.CRITICAL.value
    elif computed_score >= 60.0:
        level = SeverityLevel.HIGH.value
    elif computed_score >= 40.0:
        level = SeverityLevel.MEDIUM.value
    else:
        level = SeverityLevel.LOW.value

    return {
        "public_safety_risk": round(min(100.0, public_safety), 2),
        "public_health_risk": round(min(100.0, public_health), 2),
        "affected_people_score": round(min(100.0, affected_people), 2),
        "traffic_exposure": round(min(100.0, traffic_exposure), 2),
        "environmental_impact": round(min(100.0, environmental_impact), 2),
        "infrastructure_damage": round(min(100.0, infrastructure_damage), 2),
        "waiting_time_penalty": round(waiting_penalty, 2),
        "inspection_adjustment": round(inspection_adjustment, 2),
        "computed_score": computed_score,
        "severity_level": level,
        "is_critical_hazard": is_critical_hazard,
        "escalation_reason": "; ".join(escalation_reasons) if escalation_reasons else None,
        "factor_breakdown": {
            "weights": {
                "public_safety": 0.24,
                "public_health": 0.20,
                "affected_people": 0.14,
                "traffic_exposure": 0.16,
                "environmental_impact": 0.12,
                "infrastructure_damage": 0.14,
            },
            "waiting_penalty_added": round(waiting_penalty, 2),
            "inspection_adjustment_added": round(inspection_adjustment, 2),
        },
    }
