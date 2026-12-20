from tests.conftest import auth_header


def test_gis_ward_resolution_and_road_route(client):
    res = client.get("/api/v1/gis/resolve-ward?lat=17.3910&lng=78.4762")
    assert res.status_code == 200
    assert res.json()["ward"]["code"] == "W-06"

    route = client.get("/api/v1/gis/road-route?from_lat=17.385&from_lng=78.486&to_lat=17.415&to_lng=78.435")
    assert route.status_code == 200
    rj = route.json()
    # Road-network distance is strictly larger than straight-line distance
    assert rj["distance_km"] > rj["straight_line_km"]
    assert rj["duration_min"] > 0


def test_qwaste_iot_telemetry_and_quantum_dispatch(client):
    # ESP32 ultrasonic + load cell telemetry ping
    tel = client.post(
        "/api/v1/waste-iot/telemetry",
        json={"bin_code": "BIN-001", "device_id": "ESP32-TEST", "distance_cm": 5.0, "weight_kg": 235.0, "battery_pct": 91.0},
    )
    assert tel.status_code == 200, tel.text
    assert tel.json()["status"] == "overflowing"
    assert tel.json()["fill_level_pct"] >= 85.0

    # Sanitation admin triggers Q-Waste Quantum Dispatch
    san_hdr = auth_header(client, "admin.sanitation@qcivic.gov")
    disp = client.post("/api/v1/waste-iot/dispatch-quantum?max_bins=3", headers=san_hdr)
    assert disp.status_code == 200, disp.text
    dj = disp.json()
    assert dj["knapsack_summary"]["selected_count"] >= 1
    assert len(dj["routes"]) >= 1


def test_city_simulation_step(client):
    admin_hdr = auth_header(client, "superadmin@qcivic.gov")
    sim = client.post(
        "/api/v1/simulation/step",
        headers=admin_hdr,
        json={"new_complaints_count": 2, "overflow_bins_count": 2, "move_vehicles": True, "toggle_worker_absences": 1},
    )
    assert sim.status_code == 200, sim.text
    sj = sim.json()
    assert len(sj["created_complaints"]) == 2
    assert len(sj["overflowed_bins"]) == 2


def test_area_snapshot_maps_all_sectors_for_selected_location(client):
    cz_hdr = auth_header(client, "citizen@qcivic.gov")
    # Select Banjara Hills coordinates (17.4156, 78.4347 -> W-02)
    snap = client.get("/api/v1/gis/area-snapshot?lat=17.4156&lng=78.4347", headers=cz_hdr)
    assert snap.status_code == 200, snap.text
    sj = snap.json()
    assert sj["ward"]["code"] == "W-02"
    assert len(sj["sector_breakdown"]) == 6
    assert all(c["ward_id"] == sj["ward"]["id"] or c["distance_km"] <= 5.0 for c in sj["complaints"])

    # Exact location outside Hyderabad (e.g. 16.5062, 80.6480) must NOT map to a dummy Hyderabad ward or dummy complaints
    outside = client.get("/api/v1/gis/area-snapshot?lat=16.5062&lng=80.6480", headers=cz_hdr)
    assert outside.status_code == 200, outside.text
    oj = outside.json()
    assert oj["ward"] is None
    assert oj["complaints"] == []
    assert oj["waste_bins"] == []
