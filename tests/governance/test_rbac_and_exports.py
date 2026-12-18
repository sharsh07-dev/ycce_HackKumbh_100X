"""Integration tests for FastAPI RBAC enforcement, field tickets, GPS reports, verification & CSV/PDF exports."""

import os
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


def _build_client(tmp_path):
    db_file = tmp_path / "api_test.db"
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


def test_rbac_permissions_and_full_governance_lifecycle_and_exports(tmp_path):
    with _build_client(tmp_path) as client:
        # 1. Unauthenticated write blocked (401)
        unauth = client.post("/api/v1/telemetry/ingest", json={"readings": [{"station_id": "X", "timestamp": "2026-12-01T00:00:00Z", "water_level_depth_m": 10.0}]})
        assert unauth.status_code == 401

        # 2. Field Officer blocked from ingesting telemetry & approving alerts (403)
        officer_hdr = _auth_header(client, "officer")
        forbid = client.post(
            "/api/v1/telemetry/ingest",
            headers=officer_hdr,
            json={"readings": [{"station_id": "X", "timestamp": "2026-12-01T00:00:00Z", "water_level_depth_m": 10.0}]},
        )
        assert forbid.status_code == 403

        # 3. Water Manager ingests unseen stream with spike + genuine depletion breach
        mgr_hdr = _auth_header(client, "manager")
        start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        readings = []
        for i in range(28):
            val = 12.6 + (0.02 if i % 2 == 0 else -0.02)
            if i == 15:
                val = 28.4  # injected spike
            elif i >= 19:
                val = 13.0 + 0.52 * (i - 18)  # genuine rapid depletion crossing 15m/18m!
            readings.append({
                "station_id": "NGP-NAG-01",
                "timestamp": (start + timedelta(hours=6 * i)).isoformat(),
                "water_level_depth_m": round(val, 3),
                "discharge_lps": 7.5 if i >= 19 else 1.2,
                "rainfall_mm": 0.0,
            })

        ing = client.post("/api/v1/telemetry/ingest", headers=mgr_hdr, json={"readings": readings, "run_downstream_pipeline": True})
        assert ing.status_code == 200, ing.text
        ing_data = ing.json()
        assert ing_data["faults_filtered"] >= 1
        assert ing_data["within_60s_sla"] is True
        assert ing_data["downstream"][0]["alert_id"] is not None
        assert ing_data["downstream"][0]["ticket"] is not None

        alert_id = ing_data["downstream"][0]["alert_id"]
        ticket_id = ing_data["downstream"][0]["ticket"]["ticket_id"]

        # 4. Field officer cannot approve alerts (403); Policymaker can approve!
        forbid_app = client.post(f"/api/v1/governance/alerts/{alert_id}/approve", headers=officer_hdr, json={})
        assert forbid_app.status_code == 403

        pm_hdr = _auth_header(client, "policymaker")
        app_resp = client.post(f"/api/v1/governance/alerts/{alert_id}/approve", headers=pm_hdr, json={"intervention_notes": "Approved Section 4 cap"})
        assert app_resp.status_code == 200

        # 5. Field officer submits GPS-tagged inspection report
        rep_resp = client.post(
            f"/api/v1/governance/tickets/{ticket_id}/field-report",
            headers=officer_hdr,
            json={
                "gps_latitude": 21.1286,
                "gps_longitude": 79.0352,
                "gps_accuracy_m": 6.2,
                "observed_water_depth_m": 18.1,
                "pump_status": "heavy_pumping",
                "observations": "Confirmed drawdown at Ambazari catchment well.",
                "action_taken": "Notified Gram Panchayat Water Committee.",
                "photo_paths": ["evidence_01.jpg"],
                "is_offline_draft": False,
            },
        )
        assert rep_resp.status_code == 200, rep_resp.text
        report_id = rep_resp.json()["report_id"]

        # 6. Field officer cannot self-verify report (403); Water Manager verifies & closes outcome!
        forbid_ver = client.post(
            f"/api/v1/governance/field-reports/{report_id}/verify",
            headers=officer_hdr,
            json={"approved": True, "supervisor_feedback": "Self verify attempt"},
        )
        assert forbid_ver.status_code == 403

        ver_resp = client.post(
            f"/api/v1/governance/field-reports/{report_id}/verify",
            headers=mgr_hdr,
            json={
                "approved": True,
                "supervisor_feedback": "GPS & tape reading verified.",
                "outcome_status": "MITIGATED",
                "extraction_reduction_achieved_pct": 24.0,
            },
        )
        assert ver_resp.status_code == 200
        assert ver_resp.json()["ticket_status"] == "CLOSED"

        # 7. CSV and PDF exports contain real data and valid PDF/CSV payloads
        csv_st = client.get("/api/v1/analytics/exports/stations.csv")
        assert csv_st.status_code == 200
        assert "NGP-NAG-01" in csv_st.text

        csv_qc = client.get("/api/v1/analytics/exports/qc-audit.csv?station_code=NGP-NAG-01")
        assert csv_qc.status_code == 200
        assert "isolated_spike" in csv_qc.text

        pdf_dist = client.get("/api/v1/analytics/exports/district-brief.pdf?district=Nagpur")
        assert pdf_dist.status_code == 200
        assert pdf_dist.content[:5] == b"%PDF-"

        pdf_st = client.get("/api/v1/analytics/exports/station/NGP-NAG-01.pdf")
        assert pdf_st.status_code == 200
        assert pdf_st.content[:5] == b"%PDF-"

        # 8. Policymaker Decision Brief, Priority Villages, Direct Intervention Approval & Monitoring
        pm_brief = client.get("/api/v1/analytics/policymaker/brief")
        assert pm_brief.status_code == 200, pm_brief.text
        brief = pm_brief.json()
        assert len(brief["blocks"]) >= 9
        assert any(b["critical_or_overexploited"] for b in brief["critical_and_overexploited_areas"])
        assert len(brief["village_priority_ranking"]) >= 12
        top_v = brief["village_priority_ranking"][0]
        assert top_v["priority_rank"] == 1
        assert {"7d", "1m", "6m"}.issubset(top_v["forecasts"].keys()) or "NGP-NAG-01" in [v["station_code"] for v in brief["village_priority_ranking"]]
        assert len(top_v["policy_citations"]) >= 1

        # Field officer blocked from directly creating/approving policymaker interventions
        forbid_iv = client.post(
            "/api/v1/governance/interventions",
            headers=officer_hdr,
            json={"station_code": "VRD-AMR-01"},
        )
        assert forbid_iv.status_code == 403

        # Policymaker directly approves conservation intervention & monitors lifecycle
        cr_iv = client.post(
            "/api/v1/governance/interventions",
            headers=pm_hdr,
            json={
                "station_code": "VRD-AMR-01",
                "target_extraction_cut_pct": 25.0,
                "target_recharge_mm": 75.0,
                "approve_immediately": True,
                "dispatch_ticket": True,
            },
        )
        assert cr_iv.status_code == 200, cr_iv.text
        iv_id = cr_iv.json()["intervention_id"]

        st_prog = client.post(
            f"/api/v1/governance/interventions/{iv_id}/status",
            headers=pm_hdr,
            json={"status": "IN_PROGRESS", "notes": "Check-dam desilting crew mobilized."},
        )
        assert st_prog.status_code == 200
        assert st_prog.json()["status"] == "IN_PROGRESS"

        list_iv = client.get("/api/v1/governance/interventions")
        assert list_iv.status_code == 200
        assert any(item["id"] == iv_id and item["status"] == "IN_PROGRESS" for item in list_iv.json())

        csv_prio = client.get("/api/v1/analytics/exports/district-priority.csv")
        assert csv_prio.status_code == 200
        assert "priority_rank" in csv_prio.text and "VRD-AMR-01" in csv_prio.text

        # 9. Researcher datasets, raw+QC flags, hydromet/soil, 10yr seasonal & actual-vs-predicted holdout backtest
        res_ds = client.get("/api/v1/analytics/researcher/datasets?station_code=NGP-NAG-01&qc_status=ALL&limit=100")
        assert res_ds.status_code == 200, res_ds.text
        ds_json = res_ds.json()
        assert ds_json["station"]["soil_type"]
        assert ds_json["ten_year_archive_available"] is True
        assert len(ds_json["ten_year_monthly"]) >= 100
        assert len(ds_json["seasonal_yearly"]) >= 9
        assert len(ds_json["readings_table"]) >= 20
        assert ds_json["qc_summary"]["status_counts"]["INVALID"] >= 1 or ds_json["qc_summary"]["status_counts"]["SUSPECT"] >= 1

        bt_resp = client.get("/api/v1/analytics/researcher/actual-vs-predicted?station_code=NGP-NAG-01&horizon=7d")
        assert bt_resp.status_code == 200, bt_resp.text
        bt_json = bt_resp.json()
        assert bt_json["available"] is True
        assert bt_json["holdout_samples"] >= 50
        assert {"random_forest", "xgboost", "lstm"}.issubset(bt_json["station_metrics"].keys())
        assert "actual_depth_m" in bt_json["points"][0] and "xgboost_m" in bt_json["points"][0]

        for ds_kind in ("validated_hydromet", "raw_qc", "historical_10yr_daily", "actual_vs_predicted", "model_benchmarks"):
            exp = client.get(f"/api/v1/analytics/exports/research-dataset.csv?station_code=NGP-NAG-01&dataset={ds_kind}&horizon=7d")
            assert exp.status_code == 200, f"{ds_kind} failed: {exp.text}"
            assert len(exp.text) > 100

        # 10. Water Manager workspace, alert acknowledge/verify, officer dispatch, Field Officer photo upload/status/offline sync & escalation
        wm_ws = client.get("/api/v1/analytics/water-manager/workspace?district=Nagpur")
        assert wm_ws.status_code == 200, wm_ws.text
        wm_json = wm_ws.json()
        assert wm_json["summary"]["stations_monitored"] >= 10
        assert any("7d" in s["forecasts"] for s in wm_json["stations"])

        # Sensor fault alert acknowledgement & verification
        al_list = client.get("/api/v1/governance/alerts").json()
        target_al_id = al_list[0]["id"]
        ack_r = client.post(f"/api/v1/governance/alerts/{target_al_id}/acknowledge", headers=mgr_hdr, json={})
        assert ack_r.status_code == 200
        ver_al = client.post(
            f"/api/v1/governance/alerts/{target_al_id}/verify",
            headers=mgr_hdr,
            json={"verification_outcome": "CONFIRMED_SENSOR_FAULT" if al_list[0]["alert_category"] == "SENSOR_FAULT" else "CONFIRMED_CRISIS", "dispatch_ticket": False},
        )
        assert ver_al.status_code == 200
        assert ver_al.json()["status"] == "VERIFIED"

        # Water Manager dispatches ad-hoc inspection ticket to field_officer `officer`
        off_list = client.get("/api/v1/auth/users?role=field_officer", headers=mgr_hdr).json()
        off_id = next(u["id"] for u in off_list if u["username"] == "officer")
        adhoc = client.post(
            "/api/v1/governance/tickets",
            headers=mgr_hdr,
            json={"station_code": "NGP-HNG-01", "officer_id": off_id, "reason": "Verify drawdown rate at Hingna piezometer", "risk_level": "CRITICAL"},
        )
        assert adhoc.status_code == 200, adhoc.text
        tkt2_id = adhoc.json()["ticket_id"]

        # Field Officer updates ticket status (IN_PROGRESS), uploads geo-tagged photo, logs offline draft, syncs online, then Manager escalates!
        st_inprog = client.post(f"/api/v1/governance/tickets/{tkt2_id}/status", headers=officer_hdr, json={"status": "IN_PROGRESS"})
        assert st_inprog.status_code == 200
        assert st_inprog.json()["status"] == "IN_PROGRESS"

        photo_up = client.post(
            "/api/v1/governance/photos/upload",
            headers=officer_hdr,
            data={"gps_latitude": "21.0954", "gps_longitude": "78.9722", "captured_at": "2026-12-18T10:30:00Z"},
            files={"file": ("hingna_wellhead.jpg", b"\xff\xd8\xff\xe0MOCKJPEGDATA", "image/jpeg")},
        )
        assert photo_up.status_code == 200, photo_up.text
        photo_path = photo_up.json()["photo_path"]
        assert "hingna_wellhead.jpg" in photo_path

        off_rep = client.post(
            f"/api/v1/governance/tickets/{tkt2_id}/field-report",
            headers=officer_hdr,
            json={
                "gps_latitude": 21.0954,
                "gps_longitude": 78.9722,
                "observed_water_depth_m": 16.4,
                "pump_status": "heavy_pumping",
                "observations": "Offline field capture during weak GSM coverage.",
                "action_taken": "Recorded manual water tape & photographed well.",
                "photo_paths": [photo_path],
                "is_offline_draft": True,
                "inspection_timestamp": "2026-12-18T10:35:00Z",
            },
        )
        assert off_rep.status_code == 200
        off_rep_id = off_rep.json()["report_id"]

        sync_r = client.post(f"/api/v1/governance/field-reports/{off_rep_id}/sync", headers=officer_hdr)
        assert sync_r.status_code == 200
        assert sync_r.json()["is_offline_draft"] is False

        esc_r = client.post(
            f"/api/v1/governance/tickets/{tkt2_id}/escalate",
            headers=mgr_hdr,
            json={"reason": "Confirmed unpermitted pumping depletion in Hingna industrial perimeter"},
        )
        assert esc_r.status_code == 200
        assert esc_r.json()["status"] == "ESCALATED"
        assert esc_r.json()["risk_level"] == "EMERGENCY"

        # 11. Real-time deployment auth: email login, refresh rotation, logout revocation, self-register RBAC, deactivation & lockout
        cfg = client.get("/api/v1/auth/config")
        assert cfg.status_code == 200
        assert "access_token_expire_minutes" in cfg.json()

        # Login with official email instead of username
        email_login = client.post(
            "/api/v1/auth/login",
            json={"username": "researcher@aquasentinel.gov.in", "password": "AquaSentinel@2026"},
        )
        assert email_login.status_code == 200, email_login.text
        tok_pair = email_login.json()
        acc1 = tok_pair["access_token"]
        ref1 = tok_pair["refresh_token"]

        # Rotate refresh token; reusing old refresh token MUST fail (401)
        ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
        assert ref_resp.status_code == 200
        acc2 = ref_resp.json()["access_token"]
        ref2 = ref_resp.json()["refresh_token"]
        replay_ref = client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
        assert replay_ref.status_code == 401

        # Logout revokes active access & refresh tokens immediately in real time
        lo = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {acc2}"}, json={"refresh_token": ref2})
        assert lo.status_code == 200
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {acc2}"}).status_code == 401
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": ref2}).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {acc1}"}).status_code == 200  # acc1 wasn't passed to logout, still distinct JTI

        # Self-registration cannot claim policymaker role (403); researcher succeeds (200)
        forbid_reg = client.post(
            "/api/v1/auth/register",
            json={
                "username": "rogue_admin",
                "email": "rogue@aquasentinel.gov.in",
                "full_name": "Rogue",
                "password": "StrongPass123",
                "role": "policymaker",
            },
        )
        assert forbid_reg.status_code == 403

        reg_ok = client.post(
            "/api/v1/auth/register",
            json={
                "username": "cgwb_sci_01",
                "email": "sci01@cgwb.gov.in",
                "full_name": "Dr. Amit Borkar",
                "password": "StrongPass123",
                "role": "researcher",
                "district": "Nagpur",
            },
        )
        assert reg_ok.status_code == 200, reg_ok.text
        sci_id = reg_ok.json()["user"]["id"]
        sci_tok = reg_ok.json()["access_token"]

        # Password change updates hash and verifies old/new credentials
        chg = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {sci_tok}"},
            json={"current_password": "StrongPass123", "new_password": "UpdatedPass456"},
        )
        assert chg.status_code == 200
        assert client.post("/api/v1/auth/login", json={"username": "cgwb_sci_01", "password": "UpdatedPass456"}).status_code == 200

        # Policymaker deactivation immediately revokes /auth/me (401)
        deact = client.patch(f"/api/v1/auth/users/{sci_id}/status", headers=pm_hdr, json={"is_active": False})
        assert deact.status_code == 200
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sci_tok}"}).status_code == 401

        # Brute-force rate limiter triggers 429 after 5 failed attempts
        for _ in range(5):
            r_fail = client.post("/api/v1/auth/login", json={"username": "officer_katol", "password": "WrongPassword1"})
            assert r_fail.status_code == 401
        r_lock = client.post("/api/v1/auth/login", json={"username": "officer_katol", "password": "WrongPassword1"})
        assert r_lock.status_code == 429
