"""Phase 3 Automated Live Stage Test (< 60s end-to-end SLA).

Simulates an unseen DWLR station telemetry stream containing:
1. An isolated faulty sensor spike (+28.9m) AND a 6-step flatline stuck-sensor sequence, AND
2. A genuine rapid groundwater depletion threshold breach crossing warning -> critical thresholds.

Verifies all 6 HackKumbh SDG-04 judge pass/fail criteria over real FastAPI endpoints and DB reload.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient


def _auth_headers(client: TestClient, username: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/dev-quick-login", json={"username": username})
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _build_unseen_stage_stream(station_code: str, start: datetime) -> list[dict]:
    """Construct a chronological 6-hour stream with fault artifacts + genuine depletion."""
    rows: list[dict] = []
    station_meta = {
        "station_name": "Hingna Live Stage Unseen DWLR",
        "district": "Nagpur",
        "taluka": "Hingna",
        "state": "Maharashtra",
        "latitude": 21.0894,
        "longitude": 78.9612,
        "aquifer_type": "Deccan Basalt",
        "specific_yield": 0.025,
        "well_depth_m": 65.0,
        "watch_threshold_m": 12.0,
        "warning_threshold_m": 15.0,
        "critical_threshold_m": 18.0,
        "emergency_threshold_m": 22.0,
    }

    # Phase A (steps 0..23): stable baseline ~11.2m with isolated faulty spike + 6-pt flatline
    depths_a: list[float] = []
    for i in range(24):
        if i == 10:
            depths_a.append(28.90)  # Faulty isolated sensor spike (+17.7m jump & immediate return)
        elif 13 <= i <= 18:
            depths_a.append(11.42)  # Faulty stuck flatline sensor (6 identical samples)
        else:
            depths_a.append(round(11.15 + (i % 4) * 0.04, 3))

    for idx, depth in enumerate(depths_a):
        ts = start + timedelta(hours=6 * idx)
        rows.append(
            {
                "station_id": station_code,
                "timestamp": ts.isoformat(),
                "water_level_depth_m": depth,
                "rainfall_mm": 0.0,
                "temperature_c": 34.2,
                "discharge_lps": 0.6,
                "source": "live_stage_unseen_stream",
                **station_meta,
            }
        )

    # Phase B (steps 24..59): genuine sustained multi-day depletion breaching warning (15m) & critical (18m)
    base_idx = len(depths_a)
    for k in range(36):
        ts = start + timedelta(hours=6 * (base_idx + k))
        # Smooth hydrogeological drawdown from 11.4m -> 20.4m (0.25m per 6h step = ~1m/day under 10.5 lps pumping)
        depth = round(11.45 + 0.25 * (k + 1) + (k % 2) * 0.02, 3)
        rows.append(
            {
                "station_id": station_code,
                "timestamp": ts.isoformat(),
                "water_level_depth_m": depth,
                "rainfall_mm": 0.0,
                "temperature_c": 38.6,
                "discharge_lps": 10.5,
                "source": "live_stage_unseen_stream",
                **station_meta,
            }
        )

    return rows


def test_live_stage_end_to_end_under_60_seconds(tmp_path: Path):
    db_file = tmp_path / "live_stage_unseen.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["SKIP_HEAVY_BOOTSTRAP"] = "1"
    os.environ["BHASHINI_API_KEY"] = ""
    os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    os.environ["OMP_NUM_THREADS"] = "1"

    from app.core.config import get_settings
    from app.db.base import Base
    from app.db.seed import seed_core_entities
    from app.db.session import get_engine, reset_engine, session_scope
    from app.main import app

    get_settings.cache_clear()
    reset_engine()
    Base.metadata.create_all(bind=get_engine())
    with session_scope() as db:
        seed_core_entities(db)

    station_code = "STAGE-UNSEEN-901"
    stream_start = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)
    payload_rows = _build_unseen_stage_stream(station_code, stream_start)

    t0 = time.perf_counter()

    with TestClient(app) as client:
        mgr_headers = _auth_headers(client, "manager")
        officer_headers = _auth_headers(client, "officer")

        # Step 1: Ingest full unseen DWLR telemetry stream & run full downstream pipeline
        ingest_resp = client.post(
            "/api/v1/telemetry/ingest",
            headers=mgr_headers,
            json={
                "readings": payload_rows,
                "source": "live_stage_unseen_stream",
                "run_downstream_pipeline": True,
            },
        )
        assert ingest_resp.status_code == 200, ingest_resp.text
        ingest_data = ingest_resp.json()

        # Criterion 1: Sensor faults (spike + flatline) filtered out and NOT flagged as aquifer drops
        assert ingest_data["faults_filtered"] >= 2, f"Expected >=2 sensor faults, got {ingest_data}"

        qc_resp = client.get(f"/api/v1/telemetry/qc-events?station_code={station_code}&limit=200")
        assert qc_resp.status_code == 200, qc_resp.text
        qc_events = qc_resp.json()
        fault_events = [e for e in qc_events if e["event_category"] == "SENSOR_FAULT"]
        fault_types = {e["fault_type"] for e in fault_events}
        assert "isolated_spike" in fault_types, f"Spike missing from QC events: {fault_types}"
        assert "flatline_stuck_sensor" in fault_types, f"Flatline missing from QC events: {fault_types}"

        # Confirm the faulty 28.9m spike timestamp was excluded from valid aquifer readings
        val_resp = client.get(f"/api/v1/telemetry/validated-readings?station_code={station_code}&limit=500")
        assert val_resp.status_code == 200, val_resp.text
        val_rows = val_resp.json()
        spike_rows = [r for r in val_rows if abs(float(r["raw_value_m_bgl"]) - 28.90) < 0.01]
        assert spike_rows and spike_rows[0]["qc_status"] != "VALID"
        assert spike_rows[0]["forecast_eligible"] is False
        assert spike_rows[0]["fault_type"] == "isolated_spike"

        # Criterion 2: Genuine rapid depletion threshold breach IS classified correctly
        summary = ingest_data["station_summaries"][station_code]
        assert summary["genuine_depletion_flagged"] is True, f"Expected genuine depletion flag, got {summary}"
        downstream = [d for d in ingest_data.get("downstream", []) if d["station_code"] == station_code]
        assert len(downstream) == 1, f"Missing downstream summary for {station_code}: {ingest_data}"
        ds = downstream[0]
        assert ds["risk_level"] in ("CRITICAL", "EMERGENCY", "WARNING")
        assert ds["alert_id"] is not None

        # Criterion 3: All 3 forecast horizons (7d, 1m, 6m) updated with clean stream data
        profile_resp = client.get(f"/api/v1/stations/{station_code}/profile")
        assert profile_resp.status_code == 200, profile_resp.text
        profile = profile_resp.json()
        forecasts = profile.get("forecasts", {})
        assert {"7d", "1m", "6m"}.issubset(forecasts.keys()), f"Missing forecast horizons: {list(forecasts.keys())}"
        for hz in ("7d", "1m", "6m"):
            assert forecasts[hz]["predicted_end_depth_m"] is not None
            assert forecasts[hz]["predicted_stage_pct"] is not None
            # Must base projections on valid ~20.4m reading, never the 28.9m spike
            assert forecasts[hz]["latest_valid_observation_m"] < 23.0

        # Criterion 4: Grounded multilingual crisis alert with policy citations & offline English fallback
        alerts_resp = client.get("/api/v1/governance/alerts")
        assert alerts_resp.status_code == 200, alerts_resp.text
        station_alerts = [a for a in alerts_resp.json() if a["station_code"] == station_code]
        assert station_alerts, f"No crisis alert generated for {station_code}"
        alert = station_alerts[0]
        assert alert["alert_category"] != "SENSOR_FAULT"
        assert alert["risk_level"] in ("CRITICAL", "EMERGENCY", "WARNING")
        assert len(alert.get("evidence", [])) >= 1, "Expected grounded policy citations on crisis alert"
        assert alert["evidence"][0]["page_number"] >= 1

        # Explicitly dispatch multilingual alerts with Bhashini disabled to verify offline English fallback
        ml_resp = client.post(
            "/api/v1/governance/notifications/dispatch",
            headers=mgr_headers,
            json={
                "alert_id": alert["id"],
                "languages": ["en", "mr", "hi", "ta"],
                "use_external_bhashini": False,
            },
        )
        assert ml_resp.status_code == 200, ml_resp.text
        dispatched = ml_resp.json()["dispatched"]
        by_lang = {d["language_code"]: d for d in dispatched}
        assert {"en", "mr", "hi", "ta"}.issubset(by_lang.keys())
        assert station_code in by_lang["ta"]["message_text"]
        assert "fallback" in by_lang["ta"]["translation_provider"].lower()

        # Criterion 5: Geo-tagged Field-Officer action ticket created and geo-tagged report submitted
        ticket_info = ds["ticket"]
        assert ticket_info is not None and ticket_info.get("ticket_id")
        ticket_id = ticket_info["ticket_id"]

        report_resp = client.post(
            f"/api/v1/governance/tickets/{ticket_id}/field-report",
            headers=officer_headers,
            json={
                "gps_latitude": 21.0896,
                "gps_longitude": 78.9614,
                "gps_accuracy_m": 4.8,
                "observed_water_depth_m": 20.42,
                "pump_status": "continuous_extraction",
                "observations": "Verified rapid groundwater depletion at unseen Hingna borewell.",
                "action_taken": "Issued pumping advisory under Maharashtra Groundwater Act Section 4.",
                "photo_paths": ["hingna_stage_evidence.jpg"],
                "is_offline_draft": False,
            },
        )
        assert report_resp.status_code == 200, report_resp.text

    # Reload / re-open application against same DB to verify persistence across reloads
    reset_engine()
    with TestClient(app) as reloaded_client:
        officer_hdr_reload = _auth_headers(reloaded_client, "officer")
        tickets_resp = reloaded_client.get("/api/v1/governance/tickets", headers=officer_hdr_reload)
        assert tickets_resp.status_code == 200, tickets_resp.text
        persisted = [t for t in tickets_resp.json() if t["station_code"] == station_code]
        assert len(persisted) == 1, f"Persisted ticket not found after DB reload: {tickets_resp.json()}"
        tkt = persisted[0]
        assert len(tkt["field_reports"]) == 1
        assert abs(tkt["field_reports"][0]["gps_latitude"] - 21.0896) < 1e-4
        assert abs(tkt["field_reports"][0]["gps_longitude"] - 78.9614) < 1e-4

    elapsed_s = time.perf_counter() - t0
    print(
        f"\n[LIVE STAGE TEST PASS] station={station_code} "
        f"faults_filtered={ingest_data['faults_filtered']} "
        f"horizons={sorted(forecasts.keys())} "
        f"citations={len(alert['evidence'])} "
        f"ticket_id={ticket_id} "
        f"elapsed_seconds={elapsed_s:.2f}s"
    )
    assert elapsed_s < 60.0, f"Exceeded 60s Live Stage SLA: {elapsed_s:.2f}s"
    reset_engine()
