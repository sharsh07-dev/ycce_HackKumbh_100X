"""End-to-end tests for full CRUD across 4 role dashboards and real-time event transmission."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from fastapi.testclient import TestClient


def _build_client(tmp_path):
    db_file = tmp_path / "crud_transmission_test.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    from app.core.config import get_settings
    from app.db.session import reset_engine

    get_settings.cache_clear()
    reset_engine()
    from app.main import app

    return TestClient(app)


def _auth_header(client: TestClient, username: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": "AquaSentinel@2026"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_full_crud_across_four_dashboards_and_event_transmission(tmp_path):
    with _build_client(tmp_path) as client:
        res_hdr = _auth_header(client, "researcher")
        mgr_hdr = _auth_header(client, "manager")
        off_hdr = _auth_header(client, "officer")
        pm_hdr = _auth_header(client, "policymaker")

        # 1. RESEARCHER CRUD: Create Station -> Ingest Reading -> Update Threshold -> Edit Reading -> Delete Reading
        st_create = client.post(
            "/api/v1/stations",
            headers=res_hdr,
            json={
                "station_code": "CRUD-NGP-99",
                "name": "CRUD Test Station",
                "district": "Nagpur",
                "taluka": "Nagpur",
                "critical_threshold_m": 18.0,
            },
        )
        assert st_create.status_code == 201, st_create.text
        assert st_create.json()["station_code"] == "CRUD-NGP-99"

        st_patch = client.patch(
            "/api/v1/stations/CRUD-NGP-99",
            headers=res_hdr,
            json={"critical_threshold_m": 16.5, "name": "CRUD Test Updated"},
        )
        assert st_patch.status_code == 200, st_patch.text
        assert st_patch.json()["thresholds"]["critical"] == 16.5

        ing = client.post(
            "/api/v1/telemetry/ingest",
            headers=res_hdr,
            json={
                "source": "crud_test",
                "run_downstream_pipeline": True,
                "readings": [
                    {
                        "station_id": "CRUD-NGP-99",
                        "timestamp": datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc).isoformat(),
                        "water_level_depth_m": 17.2,
                        "discharge_lps": 4.0,
                        "rainfall_mm": 0.0,
                    },
                    {
                        "station_id": "CRUD-NGP-99",
                        "timestamp": datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc).isoformat(),
                        "water_level_depth_m": 17.8,
                        "discharge_lps": 4.5,
                        "rainfall_mm": 0.0,
                    },
                ],
            },
        )
        assert ing.status_code == 200, ing.text

        readings = client.get("/api/v1/telemetry/validated-readings?station_code=CRUD-NGP-99").json()
        assert len(readings) >= 2
        rd_id = readings[0]["id"]

        rd_patch = client.patch(
            f"/api/v1/telemetry/validated-readings/{rd_id}",
            headers=res_hdr,
            json={"validated_value_m_bgl": 17.95, "qc_status": "VALID", "reason": "Verified reading"},
        )
        assert rd_patch.status_code == 200, rd_patch.text
        assert rd_patch.json()["validated_value_m_bgl"] == 17.95

        # 2. WATER MANAGER CRUD: Create Ticket -> Edit Alert -> Delete Ticket
        tkt_res = client.post(
            "/api/v1/governance/tickets",
            headers=mgr_hdr,
            json={
                "station_code": "CRUD-NGP-99",
                "reason": "Inspect threshold breach",
                "risk_level": "CRITICAL",
            },
        )
        assert tkt_res.status_code == 200, tkt_res.text
        ticket_id = tkt_res.json()["ticket_id"]

        tkt_patch = client.patch(
            f"/api/v1/governance/tickets/{ticket_id}",
            headers=mgr_hdr,
            json={"status": "IN_PROGRESS", "location_label": "CRUD Updated Site"},
        )
        assert tkt_patch.status_code == 200, tkt_patch.text
        assert tkt_patch.json()["location_label"] == "CRUD Updated Site"

        # 3. FIELD OFFICER CRUD: Create Field Report -> Edit Field Report -> Delete Field Report
        rep_res = client.post(
            f"/api/v1/governance/tickets/{ticket_id}/field-report",
            headers=off_hdr,
            json={
                "gps_latitude": 21.14,
                "gps_longitude": 79.08,
                "observed_water_depth_m": 17.9,
                "pump_status": "heavy_pumping",
                "observations": "Initial inspection confirms high drawdown.",
                "action_taken": "Recorded tape depth.",
            },
        )
        assert rep_res.status_code == 200, rep_res.text
        report_id = rep_res.json()["report_id"]

        rep_patch = client.patch(
            f"/api/v1/governance/field-reports/{report_id}",
            headers=off_hdr,
            json={"observations": "Updated field measurement verified with piezometer."},
        )
        assert rep_patch.status_code == 200, rep_patch.text
        assert "Updated field measurement" in rep_patch.json()["observations"]

        rep_del = client.delete(f"/api/v1/governance/field-reports/{report_id}", headers=off_hdr)
        assert rep_del.status_code == 200 and rep_del.json()["deleted"] is True

        # 4. POLICYMAKER CRUD: Create Intervention -> Edit Intervention -> Delete Intervention
        iv_res = client.post(
            "/api/v1/governance/interventions",
            headers=pm_hdr,
            json={
                "station_code": "CRUD-NGP-99",
                "title": "Basalt Check-Dam Desilting",
                "intervention_type": "ARTIFICIAL_RECHARGE",
                "description": "Desilt upstream check-dam and regulate pumping.",
                "target_extraction_cut_pct": 20.0,
                "target_recharge_mm": 60.0,
                "approve_immediately": True,
                "dispatch_ticket": False,
            },
        )
        assert iv_res.status_code == 200, iv_res.text
        iv_id = iv_res.json()["intervention_id"]

        iv_patch = client.patch(
            f"/api/v1/governance/interventions/{iv_id}",
            headers=pm_hdr,
            json={"title": "Basalt Check-Dam Phase 2", "target_extraction_cut_pct": 30.0},
        )
        assert iv_patch.status_code == 200, iv_patch.text
        assert iv_patch.json()["target_extraction_cut_pct"] == 30.0

        iv_del = client.delete(f"/api/v1/governance/interventions/{iv_id}", headers=pm_hdr)
        assert iv_del.status_code == 200 and iv_del.json()["deleted"] is True

        # Clean up Ticket, Reading, and Station (Delete CRUD)
        tkt_del = client.delete(f"/api/v1/governance/tickets/{ticket_id}", headers=mgr_hdr)
        assert tkt_del.status_code == 200

        rd_del = client.delete(f"/api/v1/telemetry/validated-readings/{rd_id}", headers=res_hdr)
        assert rd_del.status_code == 200

        st_del = client.delete("/api/v1/stations/CRUD-NGP-99", headers=pm_hdr)
        assert st_del.status_code == 200 and st_del.json()["deleted"] is True

        # 5. Verify live cross-dashboard SSE transmission ring buffer captured the operations
        evts_res = client.get("/api/v1/events/recent?limit=25")
        assert evts_res.status_code == 200
        evts = evts_res.json()["events"]
        pairs = {(e["entity"], e["action"]) for e in evts}
        assert ("station", "created") in pairs
        assert ("station", "updated") in pairs
        assert ("station", "deleted") in pairs
        assert ("telemetry", "ingested") in pairs
        assert ("telemetry", "updated") in pairs
        assert ("telemetry", "deleted") in pairs
        assert ("ticket", "created") in pairs
        assert ("field_report", "created") in pairs
        assert ("intervention", "created") in pairs
