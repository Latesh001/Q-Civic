from typing import Optional
from fastapi import APIRouter, Depends

from ..auth import check_rate_limit, get_current_user
from ..database import Session, get_db
from ..models import Complaint, Department, User, Vehicle, Ward, WasteBin, Worker
from ..services.gis_service import estimate_road_travel, haversine_km, resolve_ward_for_coordinates, reverse_geocode_osm

router = APIRouter(prefix="/gis", tags=["GIS & Routing"], dependencies=[Depends(check_rate_limit)])


@router.get("/wards")
def list_wards(db: Session = Depends(get_db)):
    wards = db.query(Ward).order_by(Ward.id).all()
    return [
        {
            "id": w.id,
            "code": w.code,
            "name": w.name,
            "city": w.city,
            "zone": w.zone,
            "population": w.population,
            "centroid_lat": w.centroid_lat,
            "centroid_lng": w.centroid_lng,
            "boundary_polygon": w.boundary_polygon,
        }
        for w in wards
    ]


@router.get("/resolve-ward")
def resolve_ward(lat: float, lng: float, db: Session = Depends(get_db)):
    w = resolve_ward_for_coordinates(db, lat, lng)
    geo = reverse_geocode_osm(lat, lng)
    return {
        "ward": {
            "id": w.id,
            "code": w.code,
            "name": w.name,
            "city": w.city,
            "zone": w.zone,
            "centroid_lat": w.centroid_lat,
            "centroid_lng": w.centroid_lng,
        }
        if w
        else None,
        "location_address": geo,
    }


@router.get("/reverse-geocode")
def reverse_geocode(lat: float, lng: float):
    return reverse_geocode_osm(lat, lng)


@router.get("/area-snapshot")
def get_area_snapshot(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    ward_id: Optional[int] = None,
    radius_km: float = 5.0,
    include_synthetic: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Maps the exact selected location across all 6 municipal sectors.
    Excludes synthetic/dummy complaints and waste bins by default unless include_synthetic=true.
    """
    ward = None
    if ward_id is not None:
        ward = db.query(Ward).filter(Ward.id == ward_id).first()
    elif lat is not None and lng is not None:
        ward = resolve_ward_for_coordinates(db, lat, lng)

    ref_lat = lat if lat is not None else (ward.centroid_lat if ward else 17.385)
    ref_lng = lng if lng is not None else (ward.centroid_lng if ward else 78.4867)
    geo = reverse_geocode_osm(ref_lat, ref_lng)

    departments = db.query(Department).all()
    dept_map = {d.id: d for d in departments}

    c_q = db.query(Complaint)
    if not include_synthetic:
        c_q = c_q.filter(Complaint.is_synthetic == False)
    all_complaints = c_q.order_by(Complaint.created_at.desc()).limit(300).all()
    area_complaints = []
    sector_counts: dict[str, int] = {d.code: 0 for d in departments}

    for c in all_complaints:
        in_ward = ward is not None and c.ward_id == ward.id
        dist = haversine_km(ref_lat, ref_lng, c.latitude, c.longitude)
        if (ward is not None and in_ward) or (ward is None and dist <= radius_km):
            d = dept_map.get(c.department_id)
            if d:
                sector_counts[d.code] = sector_counts.get(d.code, 0) + 1
            area_complaints.append(
                {
                    "id": c.id,
                    "tracking_code": c.tracking_code,
                    "title": c.title,
                    "category": c.category,
                    "department_code": d.code if d else c.category,
                    "department_name": d.name if d else c.category,
                    "ward_id": c.ward_id,
                    "ward_name": c.ward_name,
                    "latitude": c.latitude,
                    "longitude": c.longitude,
                    "status": c.status,
                    "severity_level": c.severity_level,
                    "priority_score": c.priority_score,
                    "distance_km": round(dist, 2),
                }
            )

    b_q = db.query(WasteBin)
    if not include_synthetic:
        b_q = b_q.filter(WasteBin.is_synthetic == False)
    all_bins = b_q.all()
    area_bins = [
        {
            "id": b.id,
            "bin_code": b.bin_code,
            "ward_id": b.ward_id,
            "location_name": b.location_name,
            "latitude": b.latitude,
            "longitude": b.longitude,
            "fill_level_pct": b.fill_level_pct,
            "current_weight_kg": b.current_weight_kg,
            "waste_category": b.waste_category,
            "status": b.status,
        }
        for b in all_bins
        if (ward is not None and b.ward_id == ward.id) or (ward is None and haversine_km(ref_lat, ref_lng, b.latitude, b.longitude) <= radius_km)
    ]

    all_vehicles = db.query(Vehicle).all()
    if not include_synthetic:
        all_vehicles = [v for v in all_vehicles if not v.is_synthetic]
    area_vehicles = [
        {
            "id": v.id,
            "registration_no": v.registration_no,
            "vehicle_type": v.vehicle_type,
            "current_lat": v.current_lat,
            "current_lng": v.current_lng,
            "is_available": v.is_available,
        }
        for v in all_vehicles
        if (ward is not None and v.ward_id == ward.id) or (ward is None and haversine_km(ref_lat, ref_lng, v.current_lat, v.current_lng) <= radius_km)
    ]

    w_q = db.query(Worker)
    if not include_synthetic:
        w_q = w_q.filter(Worker.is_synthetic == False)
    area_workers = [
        {
            "id": w.id,
            "name": w.name,
            "role_title": w.role_title,
            "department_code": dept_map[w.department_id].code if w.department_id in dept_map else None,
            "current_lat": w.current_lat,
            "current_lng": w.current_lng,
            "is_available": w.is_available,
            "distance_km": round(haversine_km(ref_lat, ref_lng, w.current_lat, w.current_lng), 2),
        }
        for w in w_q.all()
        if (ward is not None and w.ward_id == ward.id) or (ward is None and haversine_km(ref_lat, ref_lng, w.current_lat, w.current_lng) <= radius_km)
    ]

    return {
        "center": {"lat": ref_lat, "lng": ref_lng},
        "location_address": geo,
        "ward": {
            "id": ward.id,
            "code": ward.code,
            "name": ward.name,
            "city": ward.city,
            "zone": ward.zone,
            "centroid_lat": ward.centroid_lat,
            "centroid_lng": ward.centroid_lng,
        }
        if ward
        else None,
        "sector_breakdown": [
            {"code": d.code, "name": d.name, "count": sector_counts.get(d.code, 0)}
            for d in departments
        ],
        "complaints": sorted(area_complaints, key=lambda x: x["distance_km"])[:60],
        "waste_bins": area_bins,
        "vehicles": area_vehicles,
        "workers": sorted(area_workers, key=lambda x: x["distance_km"]),
    }


@router.get("/road-route")
def get_road_route(from_lat: float, from_lng: float, to_lat: float, to_lng: float):
    return estimate_road_travel(from_lat, from_lng, to_lat, to_lng)
