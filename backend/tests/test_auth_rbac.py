from tests.conftest import auth_header


def test_citizen_registration_otp_and_login_flow(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test Citizen One",
            "email": "newcitizen@example.com",
            "mobile_number": "9888877771",
            "password": "Password123!",
            "city": "Hyderabad",
            "locality": "Abids",
            "preferred_language": "te",
        },
    )
    assert reg.status_code == 200, reg.text
    otp = reg.json()["dev_otp_preview"]

    # Unverified login blocked
    unverified_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "newcitizen@example.com", "password": "Password123!"},
    )
    assert unverified_login.status_code == 403

    # Verify OTP
    ver = client.post(
        "/api/v1/auth/verify-otp",
        json={"target": "newcitizen@example.com", "code": otp, "purpose": "register"},
    )
    assert ver.status_code == 200

    # Login succeeds + refresh works
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "newcitizen@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    tokens = login.json()
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    assert "access_token" in ref.json()


def test_rbac_blocks_citizen_from_admin_and_dept_routes(client):
    hdr = auth_header(client, "citizen@qcivic.gov")
    assert client.get("/api/v1/admin/overview", headers=hdr).status_code == 403
    assert client.get("/api/v1/departments/dashboard/roads", headers=hdr).status_code == 403
    assert client.post(
        "/api/v1/quantum/optimize",
        json={"problem_type": "qaoa_routing", "department_code": "roads"},
        headers=hdr,
    ).status_code == 403


def test_super_admin_can_provision_staff(client):
    admin_hdr = auth_header(client, "superadmin@qcivic.gov")
    res = client.post(
        "/api/v1/admin/staff",
        headers=admin_hdr,
        json={
            "full_name": "Created Roads Officer",
            "email": "created.officer@qcivic.gov",
            "mobile_number": "9888877772",
            "password": "Password123!",
            "role": "inspection_officer",
            "department_id": 2,
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["is_approved"] is True


def test_role_based_registration_for_roads_and_sanitation_departments(client):
    for dept_code, email, mobile in (
        ("roads", "roads.reg@example.com", "9888877781"),
        ("sanitation", "sanitation.reg@example.com", "9888877782"),
    ):
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"{dept_code.title()} User",
                "email": email,
                "mobile_number": mobile,
                "password": "Password123!",
                "role": "department_admin",
                "department_code": dept_code,
            },
        )
        assert reg.status_code == 200, reg.text
        otp = reg.json()["dev_otp_preview"]
        ver = client.post(
            "/api/v1/auth/verify-otp",
            json={"target": email, "code": otp, "purpose": "register"},
        )
        assert ver.status_code == 200
        login = client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": "Password123!"},
        )
        assert login.status_code == 200
        u = login.json()["user"]
        assert u["role"] == "department_admin"
        assert u["department_id"] is not None


def test_passwordless_registration_and_otp_login(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Passwordless Roads Admin",
            "email": "nopass.roads@example.com",
            "mobile_number": "9888877790",
            "role": "department_admin",
            "department_code": "roads",
        },
    )
    assert reg.status_code == 200, reg.text
    reg_otp = reg.json()["dev_otp_preview"]

    ver = client.post(
        "/api/v1/auth/verify-otp",
        json={"target": "nopass.roads@example.com", "code": reg_otp, "purpose": "register"},
    )
    assert ver.status_code == 200

    req_login = client.post("/api/v1/auth/login-otp/request", json={"target": "nopass.roads@example.com"})
    assert req_login.status_code == 200, req_login.text
    login_otp = req_login.json()["dev_otp_preview"]

    login_res = client.post(
        "/api/v1/auth/login-otp/verify",
        json={"target": "nopass.roads@example.com", "code": login_otp},
    )
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["user"]["role"] == "department_admin"


def test_single_otp_register_to_login_without_double_otp(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Single OTP Sanitation User",
            "email": "singleotp.san@example.com",
            "mobile_number": "9888877791",
            "role": "department_admin",
            "department_code": "sanitation",
        },
    )
    assert reg.status_code == 200, reg.text
    single_otp = reg.json()["dev_otp_preview"]

    # Directly verify the registration OTP on the login OTP endpoint (1 OTP total!)
    login_res = client.post(
        "/api/v1/auth/login-otp/verify",
        json={"target": "singleotp.san@example.com", "code": single_otp},
    )
    assert login_res.status_code == 200, login_res.text
    u = login_res.json()["user"]
    assert u["is_verified"] is True
    assert u["role"] == "department_admin"
