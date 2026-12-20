import json
from tests.conftest import auth_header, make_test_image_bytes


def test_cross_department_and_cross_citizen_isolation(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")
    roads_hdr = auth_header(client, "admin.roads@qcivic.gov")
    san_hdr = auth_header(client, "admin.sanitation@qcivic.gov")
    san_worker_hdr = auth_header(client, "worker.sanitation@qcivic.gov")

    # Create a Roads pothole complaint
    img = make_test_image_bytes()
    res = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={
            "title": "Deep highway pothole",
            "description": "Large pothole on main road asphalt.",
            "latitude": "17.4156",
            "longitude": "78.4347",
        },
        files={"image": ("p.jpg", img, "image/jpeg")},
    )
    assert res.status_code == 200
    cid = res.json()["id"]

    # Roads verifies complaint (generates mitigation plan)
    ver = client.post(
        f"/api/v1/departments/complaints/{cid}/verify",
        headers=roads_hdr,
        json={"decision": "approved", "notes": "Confirmed"},
    )
    assert ver.status_code == 200

    # Sanitation admin must be blocked from Roads complaint detail, status, mitigation, and email logs
    assert client.get(f"/api/v1/complaints/{cid}", headers=san_hdr).status_code == 403
    assert (
        client.post(
            f"/api/v1/departments/complaints/{cid}/status",
            headers=san_hdr,
            data={"status": "Resolved", "notes": "Hijack"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/departments/mitigation/{cid}/decision",
            headers=san_hdr,
            json={"status": "approved"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/notifications/emails?complaint_id={cid}", headers=san_hdr).json() == []

    # Roads assigns a Roads worker -> Sanitation worker cannot update that assignment
    roads_dash = client.get("/api/v1/departments/dashboard/roads", headers=roads_hdr).json()
    roads_worker = next(w for w in roads_dash["workers"] if w["is_available"])
    assign = client.post(
        "/api/v1/departments/assign",
        headers=roads_hdr,
        json={"complaint_id": cid, "worker_id": roads_worker["id"]},
    )
    assert assign.status_code == 200
    aid = assign.json()["assignment_id"]
    assert (
        client.post(
            f"/api/v1/field/assignments/{aid}/update",
            headers=san_worker_hdr,
            data={"status": "completed", "notes": "Unauthorized completion"},
        ).status_code
        == 403
    )

    # Another citizen cannot read, add evidence, or submit feedback on cid
    reg2 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Other Citizen",
            "email": "other.cz@example.com",
            "mobile_number": "9888877799",
            "role": "citizen",
        },
    )
    otp2 = reg2.json()["dev_otp_preview"]
    login2 = client.post("/api/v1/auth/login-otp/verify", json={"target": "other.cz@example.com", "code": otp2})
    other_hdr = {"Authorization": f"Bearer {login2.json()['access_token']}"}

    assert client.get(f"/api/v1/complaints/{cid}", headers=other_hdr).status_code == 403
    assert (
        client.post(
            f"/api/v1/complaints/{cid}/evidence",
            headers=other_hdr,
            data={"note": "Fake note"},
        ).status_code
        == 403
    )

    # Nearby feed redacts citizen_id
    nearby = client.get("/api/v1/complaints/nearby?lat=17.4156&lng=78.4347", headers=other_hdr).json()
    for item in nearby:
        assert "citizen_id" not in item
        assert "citizen_summary" not in item


def test_corrupt_image_returns_400_not_500_and_otp_invalidation(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")
    roads_hdr = auth_header(client, "admin.roads@qcivic.gov")

    # 1. Corrupt image on complaint creation -> 400
    bad = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={"title": "Pothole", "description": "Asphalt hole", "latitude": "17.415", "longitude": "78.435"},
        files={"image": ("fake.jpg", b"not-a-real-image-payload", "image/jpeg")},
    )
    assert bad.status_code == 400

    # 2. Valid complaint then corrupt image on status update -> 400 (not 500)
    ok = client.post(
        "/api/v1/complaints",
        headers=cz_hdr,
        data={"title": "Pothole two", "description": "Damaged road", "latitude": "17.415", "longitude": "78.435"},
    )
    cid = ok.json()["id"]
    bad_status_img = client.post(
        f"/api/v1/departments/complaints/{cid}/status",
        headers=roads_hdr,
        data={"status": "Resolved", "notes": "Done"},
        files={"evidence_image": ("evil.jpg", b"plain-text-not-jpeg", "image/jpeg")},
    )
    assert bad_status_img.status_code == 400

    # 3. Citizen cannot submit feedback before resolution or reopen an active complaint
    assert client.post(f"/api/v1/complaints/{cid}/feedback", headers=cz_hdr, json={"rating": 5, "comment": "Premature"}).status_code == 400
    assert client.post(f"/api/v1/complaints/{cid}/reconsider", headers=cz_hdr, json={"note": "Not rejected"}).status_code == 400

    # 4. Resending OTP invalidates the previous unused OTP
    r1 = client.post("/api/v1/auth/login-otp/request", json={"target": "citizen@qcivic.gov"})
    otp_old = r1.json()["dev_otp_preview"]
    r2 = client.post("/api/v1/auth/login-otp/request", json={"target": "citizen@qcivic.gov"})
    otp_new = r2.json()["dev_otp_preview"]
    if otp_old != otp_new:
        assert client.post("/api/v1/auth/login-otp/verify", json={"target": "citizen@qcivic.gov", "code": otp_old}).status_code == 400
    assert client.post("/api/v1/auth/login-otp/verify", json={"target": "citizen@qcivic.gov", "code": otp_new}).status_code == 200
