from tests.conftest import auth_header, make_test_image_bytes


def test_worker_random_map_spotting_and_cross_sector_nearby_claim(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")
    roads_hdr = auth_header(client, "admin.roads@qcivic.gov")
    san_worker_hdr = auth_header(client, "worker.sanitation@qcivic.gov")
    super_hdr = auth_header(client, "superadmin@qcivic.gov")

    # 1. Spot workers and vehicles randomly around Banjara Hills coordinates (17.4156, 78.4347)
    spot_res = client.post(
        "/api/v1/departments/resources/spot-map",
        headers=roads_hdr,
        json={
            "lat": 17.4156,
            "lng": 78.4347,
            "radius_km": 2.5,
            "department_code": "roads",
            "include_all_sectors": True,
        },
    )
    assert spot_res.status_code == 200, spot_res.text
    sj = spot_res.json()
    assert sj["workers_spotted"] >= 1
    assert len(sj["workers"]) >= 1

    # GIS area snapshot includes spotted workers
    snap = client.get("/api/v1/gis/area-snapshot?lat=17.4156&lng=78.4347&radius_km=5.0&include_synthetic=true", headers=cz_hdr)
    assert snap.status_code == 200
    assert "workers" in snap.json()

    # 2. Citizen reports a pothole (Roads sector) at exact GPS (17.4156, 78.4347)
    img = make_test_image_bytes(color=(85, 82, 78), draw_circle=True)
    comp_res = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "Deep main-road pothole near junction",
            "description": "Large pothole causing traffic slowdown on asphalt main road.",
            "latitude": "17.4156",
            "longitude": "78.4347",
        },
        files={"image": ("pothole.jpg", img, "image/jpeg")},
    )
    assert comp_res.status_code == 200, comp_res.text
    cid = comp_res.json()["id"]
    assert comp_res.json()["department_code"] == "roads"

    # 3. Nearby Sanitation worker updates/spots location near issue and sees open issues across ALL sectors
    loc_res = client.post(
        "/api/v1/field/worker-location",
        headers=san_worker_hdr,
        data={"lat": "17.4160", "lng": "78.4350", "randomize_nearby": "false"},
    )
    assert loc_res.status_code == 200, loc_res.text

    nearby_open = client.get(
        "/api/v1/field/nearby-open-issues?lat=17.4160&lng=78.4350&radius_km=10.0",
        headers=san_worker_hdr,
    )
    assert nearby_open.status_code == 200, nearby_open.text
    issue_ids = [i["id"] for i in nearby_open.json()["issues"]]
    assert cid in issue_ids

    # 4. Nearby Sanitation worker claims responsibility for the Roads pothole cross-sector!
    claim_res = client.post(
        f"/api/v1/field/issues/{cid}/claim",
        headers=san_worker_hdr,
        data={"lat": "17.4160", "lng": "78.4350", "notes": "Nearby responder taking responsibility"},
    )
    assert claim_res.status_code == 200, claim_res.text
    aid = claim_res.json()["assignment_id"]

    # Assignment appears in worker's queue with computed road route from spotted location
    my_assigns = client.get("/api/v1/field/assignments", headers=san_worker_hdr)
    assert my_assigns.status_code == 200
    claimed_item = next(a for a in my_assigns.json() if a["id"] == aid)
    assert claimed_item["navigation_route"] is not None

    # Complete the claimed issue and confirm citizen return email log
    done = client.post(
        f"/api/v1/field/assignments/{aid}/update",
        headers=san_worker_hdr,
        data={"status": "completed", "notes": "Cleared and filled temporary patch safely"},
    )
    assert done.status_code == 200 and done.json()["complaint_status"] == "Resolved"

    emails = client.get(f"/api/v1/notifications/emails?complaint_id={cid}", headers=cz_hdr).json()
    assert {"Assigned", "Resolved"}.issubset({e["complaint_status"] for e in emails})

    # 5. Super Admin Database Storage Inspector verifies persisted users, workers, complaints, assignments & emails
    dbs = client.get("/api/v1/admin/database-summary", headers=super_hdr)
    assert dbs.status_code == 200, dbs.text
    counts = dbs.json()["table_counts"]
    assert counts["users"] >= 1
    assert counts["workers"] >= 1
    assert counts["complaints"] >= 1
    assert counts["assignments"] >= 1
    assert counts["email_dispatch_logs"] >= 2
