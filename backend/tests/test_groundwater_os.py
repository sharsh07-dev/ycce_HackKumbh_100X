import os
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.db.database import Base, engine, SessionLocal
from app.services.groundwater import seed_nagpur_baseline


@pytest.fixture(scope="module")
def gw_client():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_nagpur_baseline(db)
    app = create_app()
    with TestClient(app) as client:
        yield client


def _login(client: TestClient, email: str) -> str:
    pw = os.environ.get("JALNETRA_DEMO_PASSWORD", "JalNetra@2026")
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_rbac_enforcement_and_auth(gw_client: TestClient):
    # Unauthenticated write rejected
    r_unauth = gw_client.post("/api/v1/qc/analyze", json={})
    assert r_unauth.status_code == 401

    officer_tok = _login(gw_client, "officer@jalnetra.in")
    analyst_tok = _login(gw_client, "analyst@jalnetra.in")

    # Officer can read /auth/me and start simulations, but cannot run analyst-only /qc/analyze
    r_me = gw_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {officer_tok}"})
    assert r_me.status_code == 200
    assert r_me.json()["role"] == "officer"

    r_forbidden = gw_client.post(
        "/api/v1/qc/analyze",
        json={},
        headers={"Authorization": f"Bearer {officer_tok}"},
    )
    assert r_forbidden.status_code == 403

    # Analyst can run /qc/analyze
    stations = gw_client.get("/api/v1/stations").json()["items"]
    assert len(stations) >= 8
    r_ok = gw_client.post(
        "/api/v1/qc/analyze",
        json={"station_id": stations[0]["id"]},
        headers={"Authorization": f"Bearer {analyst_tok}"},
    )
    assert r_ok.status_code == 200


def test_dashboard_and_gis_endpoints(gw_client: TestClient):
    dash = gw_client.get("/api/v1/dashboard/summary")
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["monitoring_stations"] >= 8
    assert kpis["valid_readings_30d"] > 0

    aq = gw_client.get("/api/v1/geojson/aquifers")
    assert aq.status_code == 200
    assert aq.json()["type"] == "FeatureCollection"

    bd = gw_client.get("/api/v1/geojson/boundaries")
    assert bd.status_code == 200
    assert len(bd.json()["features"]) >= 8


def test_simulation_isolated_spike_vs_genuine_depletion(gw_client: TestClient):
    officer_tok = _login(gw_client, "officer@jalnetra.in")
    headers = {"Authorization": f"Bearer {officer_tok}"}
    stations = gw_client.get("/api/v1/stations").json()["items"]
    target_station = next((s for s in stations if "UMRED" in s["station_code"]), stations[0])

    # Scenario A: Isolated spike -> flagged by QC, NO depletion alert
    sim_a = gw_client.post(
        "/api/v1/simulation/start",
        json={"station_id": target_station["id"], "scenario_type": "spike", "seed": 11, "intervals": 36},
        headers=headers,
    )
    assert sim_a.status_code == 200, sim_a.text
    body_a = sim_a.json()
    assert body_a["is_synthetic"] is True
    assert body_a["qc_summary"]["suspect_count"] >= 1
    assert body_a["depletion_summary"]["depletion_status"] == "normal"

    # Reset A
    res_reset_a = gw_client.post(f"/api/v1/simulation/{body_a['simulation_id']}/reset", headers=headers)
    assert res_reset_a.status_code == 200

    # Scenario B: Genuine depletion -> depletion candidate triggered
    sim_b = gw_client.post(
        "/api/v1/simulation/start",
        json={"station_id": target_station["id"], "scenario_type": "genuine_depletion", "seed": 12, "intervals": 48},
        headers=headers,
    )
    assert sim_b.status_code == 200, sim_b.text
    body_b = sim_b.json()
    assert body_b["depletion_summary"]["depletion_status"] in ("watch", "warning", "critical")
    assert body_b["depletion_summary"]["trend"] == "declining"

    # Reset B
    gw_client.post(f"/api/v1/simulation/{body_b['simulation_id']}/reset", headers=headers)


def test_forecast_and_alert_lifecycle(gw_client: TestClient):
    stations = gw_client.get("/api/v1/stations").json()["items"]
    katol = next((s for s in stations if "KATOL" in s["station_code"]), stations[0])

    fc = gw_client.get(f"/api/v1/forecast/{katol['id']}?horizon_days=30")
    assert fc.status_code == 200, fc.text
    fc_data = fc.json()
    assert fc_data["status"] == "ready"
    assert len(fc_data["predictions"]) == 30
    assert len(fc_data["model_comparison"]) == 4

    officer_tok = _login(gw_client, "officer@jalnetra.in")
    alerts = gw_client.get("/api/v1/alerts").json()["items"]
    assert len(alerts) >= 1
    first_alert_id = alerts[0]["id"]

    patch_res = gw_client.patch(
        f"/api/v1/alerts/{first_alert_id}/status",
        json={"status": "under_review", "reason": "Officer verifying Katol trend"},
        headers={"Authorization": f"Bearer {officer_tok}"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "under_review"


def test_dataset_csv_upload_validation(gw_client: TestClient):
    analyst_tok = _login(gw_client, "analyst@jalnetra.in")
    csv_bytes = (
        b"station_code,timestamp,depth_m_bgl\n"
        b"NGP_TEST_99,2026-12-01T00:00:00Z,10.5\n"
        b"NGP_TEST_99,2026-12-01T00:00:00Z,10.5\n"
        b"NGP_TEST_99,bad_ts,11.0\n"
    )
    resp = gw_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("test_upload.csv", csv_bytes, "text/csv")},
        data={"dataset_name": "Unit Test Upload", "dataset_type": "groundwater", "source": "Pytest"},
        headers={"Authorization": f"Bearer {analyst_tok}"},
    )
    assert resp.status_code == 201, resp.text
    report = resp.json()["validation_report"]
    assert report["accepted"] == 1
    assert report["duplicates"] == 1
    assert report["rejected"] == 2


def test_mandatory_demo_scenarios_a_b_c_and_reset(gw_client: TestClient):
    stations = gw_client.get("/api/v1/stations").json()["items"]
    umred = next((s for s in stations if "UMRED" in s["station_code"]), stations[0])
    sid = umred["id"]

    # Scenario A — Normal Baseline: [12.0, 12.1, 12.0, 12.2, 12.1, 12.0]
    res_a = gw_client.post(
        "/api/v1/simulation/start",
        json={
            "station_id": sid,
            "scenario_type": "normal",
            "custom_values": [12.0, 12.1, 12.0, 12.2, 12.1, 12.0],
            "replace_previous": True,
        },
    )
    assert res_a.status_code == 200, res_a.text
    body_a = res_a.json()
    assert body_a["is_synthetic"] is True
    assert body_a["data_origin"] == "synthetic"
    assert body_a["qc_summary"]["valid_count"] == 6
    assert body_a["qc_summary"]["suspect_count"] == 0
    assert body_a["depletion_summary"]["depletion_status"] == "normal"
    assert len(body_a["alerts"]) == 0

    # Reset A and verify status 404 afterward
    reset_a = gw_client.post(f"/api/v1/simulation/{body_a['simulation_id']}/reset")
    assert reset_a.status_code == 200
    assert reset_a.json()["deleted_readings"] == 6
    assert gw_client.get(f"/api/v1/simulation/{body_a['simulation_id']}/status").status_code == 404

    # Scenario B — Isolated Fake Spike: [12.0, 12.1, 12.2, 28.5, 12.2, 12.1]
    res_b = gw_client.post(
        "/api/v1/simulation/start",
        json={
            "station_id": sid,
            "scenario_type": "spike",
            "custom_values": [12.0, 12.1, 12.2, 28.5, 12.2, 12.1],
            "replace_previous": True,
        },
    )
    assert res_b.status_code == 200, res_b.text
    body_b = res_b.json()
    assert body_b["qc_summary"]["valid_count"] == 5
    assert body_b["qc_summary"]["suspect_count"] == 1
    flagged_b = [r for r in body_b["readings"] if r["qc_status"] == "suspect"]
    assert len(flagged_b) == 1
    assert flagged_b[0]["raw_value"] == 28.5
    assert flagged_b[0]["processed_value"] is None
    assert flagged_b[0]["fault_type"] == "spike"
    assert flagged_b[0]["detection_method"] == "hampel_filter"
    assert "Hampel" in flagged_b[0]["reason"]
    assert body_b["depletion_summary"]["depletion_status"] == "normal"
    assert [a["alert_type"] for a in body_b["alerts"]] == ["sensor_fault"]

    # Check GET /simulation/{id}/status reconstructs full summaries cleanly
    status_b = gw_client.get(f"/api/v1/simulation/{body_b['simulation_id']}/status")
    assert status_b.status_code == 200
    assert status_b.json()["qc_summary"]["suspect_count"] == 1
    assert status_b.json()["depletion_summary"]["depletion_status"] == "normal"

    # Scenario C — Combined (Genuine Depletion + Fake Spike): [12.0, 12.3, 12.6, 28.5, 13.2, 13.6]
    res_c = gw_client.post(
        "/api/v1/simulation/start",
        json={
            "station_id": sid,
            "scenario_type": "combined",
            "custom_values": [12.0, 12.3, 12.6, 28.5, 13.2, 13.6],
            "replace_previous": True,
        },
    )
    assert res_c.status_code == 200, res_c.text
    body_c = res_c.json()
    assert body_c["qc_summary"]["valid_count"] == 5
    assert body_c["qc_summary"]["suspect_count"] == 1
    flagged_c = [r for r in body_c["readings"] if r["qc_status"] == "suspect"]
    assert len(flagged_c) == 1
    assert flagged_c[0]["raw_value"] == 28.5
    assert flagged_c[0]["fault_type"] == "spike"
    assert body_c["depletion_summary"]["depletion_status"] in ("warning", "critical")
    assert body_c["depletion_summary"]["trend"] == "declining"

    alert_types_c = sorted(a["alert_type"] for a in body_c["alerts"])
    assert alert_types_c == ["depletion", "sensor_fault"]
    dep_alert = next(a for a in body_c["alerts"] if a["alert_type"] == "depletion")

    # Verify recommendations & multilingual advisory
    rec_resp = gw_client.get(f"/api/v1/recommendations/{dep_alert['id']}")
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    assert any("Prioritize field" in r["action_text"] for r in rec_data["recommendations"])
    assert set(rec_data["multilingual_advisory"]["translations"].keys()) == {"en", "mr", "hi"}

    # Smooth trend [12.0, 12.3, 12.6, 12.9, 13.2, 13.6] must NOT trigger false spike
    res_smooth = gw_client.post(
        "/api/v1/simulation/start",
        json={
            "station_id": sid,
            "scenario_type": "genuine_depletion",
            "custom_values": [12.0, 12.3, 12.6, 12.9, 13.2, 13.6],
            "replace_previous": True,
        },
    )
    assert res_smooth.status_code == 200
    assert res_smooth.json()["qc_summary"]["suspect_count"] == 0
    gw_client.post(f"/api/v1/simulation/{res_smooth.json()['simulation_id']}/reset")


def test_iot_readings_ingestion_and_2024_assessment(gw_client: TestClient):
    stations = gw_client.get("/api/v1/stations").json()["items"]
    ramtek = next((s for s in stations if "RAMTEK" in s["station_code"]), stations[0])

    # Clear any prior testbed readings
    gw_client.delete(f"/api/v1/iot/readings?station_id={ramtek['id']}")

    # Push live IoT testbed spike -> must tag iot_testbed, preserve raw_value, catch via QC
    iot_res = gw_client.post(
        "/api/v1/iot/readings",
        json={
            "station_id": ramtek["id"],
            "depth_m_bgl": 29.4,
            "device_id": "esp32-nagpur-01",
            "temperature_c": 26.8,
            "tds_ppm": 340,
        },
    )
    assert iot_res.status_code == 201, iot_res.text
    iot_body = iot_res.json()
    assert iot_body["source"] == "iot_testbed"
    assert iot_body["data_origin"] == "iot_testbed"
    assert iot_body["is_synthetic"] is False
    assert iot_body["reading"]["raw_value"] == 29.4
    assert iot_body["reading"]["qc_status"] == "suspect"
    assert iot_body["reading"]["fault_type"] == "spike"

    # Verify list & cleanup
    iot_list = gw_client.get(f"/api/v1/iot/readings?station_id={ramtek['id']}").json()
    assert iot_list["count"] >= 1
    assert iot_list["readings"][-1]["source"] == "iot_testbed"
    del_res = gw_client.delete(f"/api/v1/iot/readings?station_id={ramtek['id']}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted_iot_readings"] >= 1

    # Verify Official 2024 Nagpur Assessment has all 14 units including Nagpur City (Urban)
    ass = gw_client.get("/api/v1/assessment/nagpur-2024").json()
    assert ass["badge"] == "Official 2024 Assessment"
    assert ass["assessed_units_count"] == 14
    assert len(ass["blocks"]) == 14
    assert any("Nagpur City" in b["assessment_unit"] for b in ass["blocks"])
