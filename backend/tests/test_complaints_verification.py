import json
from tests.conftest import auth_header, make_test_image_bytes


def test_genuine_duplicate_and_gps_mismatch_complaints(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")
    img_bytes = make_test_image_bytes(color=(130, 100, 80), draw_circle=True)

    # 1. Genuine pothole complaint (with GPS far away — must NOT mark citizen fraudulent!)
    res1 = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "Large pothole in central traffic lane near hospital",
            "description": "Deep dangerous pothole on main road central lane near hospital junction.",
            "latitude": "17.3910",
            "longitude": "78.4762",
            "citizen_gps_lat": "17.4850",
            "citizen_gps_lng": "78.4138",
            "location_manually_corrected": "true",
            "module_metadata": json.dumps({"road_category": "main_road", "pothole_position": "central_lane", "damage_extent": "large"}),
        },
        files={"image": ("pothole.jpg", img_bytes, "image/jpeg")},
    )
    assert res1.status_code == 200, res1.text
    c1 = res1.json()
    assert c1["category"] == "pothole"
    assert c1["department_code"] == "roads"
    assert c1["verification"]["recommended_status"] == "Likely genuine"
    assert c1["severity_level"] == "Critical"
    assert c1["is_critical_hazard"] is True

    # 2. Exact duplicate photograph detection
    res2 = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "Duplicate pothole report",
            "description": "Reporting same pothole image again.",
            "latitude": "17.3911",
            "longitude": "78.4763",
        },
        files={"image": ("dup.jpg", img_bytes, "image/jpeg")},
    )
    assert res2.status_code == 200, res2.text
    c2 = res2.json()
    assert c2["verification"]["recommended_status"] == "Duplicate"


def test_low_confidence_routes_to_manual_and_water_contamination_escalates(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")

    # Ambiguous complaint -> needs_manual_routing=True
    amb = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "General issue",
            "description": "Something looks broken here",
            "latitude": "17.3850",
            "longitude": "78.4867",
        },
    )
    assert amb.status_code == 200
    assert amb.json()["needs_manual_routing"] is True

    # Suspected water contamination -> immediate critical escalation
    water = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "Suspected contaminated drinking water in tap",
            "description": "Foul smell and discolored drinking water coming from public pipeline.",
            "latitude": "17.3855",
            "longitude": "78.4860",
            "module_metadata": json.dumps({"suspected_contamination": True}),
        },
    )
    assert water.status_code == 200
    wj = water.json()
    assert wj["category"] == "water"
    assert wj["is_critical_hazard"] is True
    assert wj["status"] == "Escalated"
