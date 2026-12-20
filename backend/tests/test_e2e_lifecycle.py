import json
from tests.conftest import auth_header, make_test_image_bytes


def test_complete_end_to_end_civic_resolution_lifecycle(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")
    roads_hdr = auth_header(client, "admin.roads@qcivic.gov")
    worker_hdr = auth_header(client, "worker.roads@qcivic.gov")

    # 1. Citizen raises a pothole complaint with camera/upload image
    img = make_test_image_bytes(color=(90, 85, 80), draw_circle=True)
    create_res = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "Pothole near residential school gate",
            "description": "Damaged asphalt pothole outside school creating hazard.",
            "latitude": "17.4156",
            "longitude": "78.4347",
            "module_metadata": json.dumps({"road_category": "residential", "pothole_position": "roadside", "damage_extent": "moderate"}),
        },
        files={"image": ("road.jpg", img, "image/jpeg")},
    )
    assert create_res.status_code == 200, create_res.text
    comp = create_res.json()
    cid = comp["id"]
    assert comp["department_code"] == "roads"

    # 2. Officer verifies complaint -> calculates severity & generates mitigation plan
    ver_res = client.post(
        f"/api/v1/departments/complaints/{cid}/verify",
        headers=roads_hdr,
        json={"decision": "approved", "notes": "Confirmed on inspection", "inspection_adjustment": 5.0},
    )
    assert ver_res.status_code == 200, ver_res.text
    verified = ver_res.json()
    assert verified["status"] in ("Verified", "Escalated")
    assert verified["mitigation_plan"] is not None

    # 3. Department admin approves mitigation plan & assigns field worker + vehicle
    mp_res = client.post(
        f"/api/v1/departments/mitigation/{cid}/decision",
        headers=roads_hdr,
        json={"status": "approved"},
    )
    assert mp_res.status_code == 200

    dash = client.get("/api/v1/departments/dashboard/roads", headers=roads_hdr).json()
    avail_worker = next(w for w in dash["workers"] if w["is_available"] and "Roads Field Crew" in w["name"])
    avail_veh = next(v for v in dash["vehicles"] if v["is_available"])

    assign_res = client.post(
        "/api/v1/departments/assign",
        headers=roads_hdr,
        json={
            "complaint_id": cid,
            "worker_id": avail_worker["id"],
            "vehicle_id": avail_veh["id"],
            "equipment_list": ["Plate compactor", "Safety cones"],
        },
    )
    assert assign_res.status_code == 200, assign_res.text
    aid = assign_res.json()["assignment_id"]

    # 4. Field worker submits completion evidence photo
    after_img = make_test_image_bytes(color=(60, 60, 62), draw_circle=False)
    comp_res = client.post(
        f"/api/v1/field/assignments/{aid}/update",
        headers=worker_hdr,
        data={"status": "completed", "notes": "Patched and compacted pothole"},
        files={"completion_image": ("after.jpg", after_img, "image/jpeg")},
    )
    assert comp_res.status_code == 200, comp_res.text
    assert comp_res.json()["complaint_status"] == "Resolved"

    # 5. Citizen receives resolution notification & submits feedback
    notifs = client.get("/api/v1/notifications", headers=cz_hdr).json()
    assert any(n["related_complaint_id"] == cid for n in notifs)

    fb = client.post(
        f"/api/v1/complaints/{cid}/feedback",
        headers=cz_hdr,
        json={"rating": 5, "comment": "Prompt repair!"},
    )
    assert fb.status_code == 200
    assert fb.json()["complaint"]["status"] == "Closed"

    # 6. Test rejection + citizen reconsideration flow
    create_res2 = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={"title": "Small footpath crack", "description": "Pavement crack near park", "latitude": "17.416", "longitude": "78.435"},
    )
    cid2 = create_res2.json()["id"]
    rej = client.post(
        f"/api/v1/departments/complaints/{cid2}/verify",
        headers=roads_hdr,
        json={"decision": "rejected", "rejection_reason": "Photo missing"},
    )
    assert rej.status_code == 200 and rej.json()["status"] == "Rejected"

    reopen = client.post(
        f"/api/v1/complaints/{cid2}/reconsider",
        headers=cz_hdr,
        json={"note": "Will attach daylight photo shortly"},
    )
    assert reopen.status_code == 200 and reopen.json()["status"] == "Reopened"

    # 7. Verify return email dispatch logs were recorded for citizen@qcivic.gov across all lifecycle steps
    emails = client.get(f"/api/v1/notifications/emails?complaint_id={cid}", headers=cz_hdr).json()
    statuses_emailed = {e["complaint_status"] for e in emails}
    assert {"Under Review", "Verified", "Prioritized", "Assigned", "Resolved", "Closed"}.issubset(statuses_emailed)
    assert all(e["recipient_email"] == "citizen@qcivic.gov" for e in emails)

    emails2 = client.get(f"/api/v1/notifications/emails?complaint_id={cid2}", headers=cz_hdr).json()
    assert {"Rejected", "Reopened"}.issubset({e["complaint_status"] for e in emails2})

    # 8. Test direct Department Admin status updates ("In Progress" / Under Work -> "Resolved") with completion photo & return email
    create_res3 = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={"title": "Pothole repair check", "description": "Asphalt pothole on main road", "latitude": "17.417", "longitude": "78.436"},
    )
    cid3 = create_res3.json()["id"]

    s1 = client.post(
        f"/api/v1/departments/complaints/{cid3}/status",
        headers=roads_hdr,
        data={"status": "In Progress", "notes": "Crew started bitumen patching work"},
    )
    assert s1.status_code == 200 and s1.json()["status"] == "In Progress"

    s2 = client.post(
        f"/api/v1/departments/complaints/{cid3}/status",
        headers=roads_hdr,
        data={"status": "Resolved", "notes": "Pothole fully patched and road reopened"},
        files={"evidence_image": ("done.jpg", after_img, "image/jpeg")},
    )
    assert s2.status_code == 200 and s2.json()["status"] == "Resolved"

    emails3 = client.get(f"/api/v1/notifications/emails?complaint_id={cid3}", headers=cz_hdr).json()
    assert {"Under Review", "In Progress", "Resolved"}.issubset({e["complaint_status"] for e in emails3})
