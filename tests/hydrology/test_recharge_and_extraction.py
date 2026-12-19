"""Automated tests for Real-Time Recharge & Extraction Analytics (QC-only, no mocked outputs)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


def _build_client(tmp_path):
    db_file = tmp_path / "hydrology_test.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    from app.core.config import get_settings
    from app.db.session import reset_engine

    get_settings.cache_clear()
    reset_engine()
    from app.main import app

    return TestClient(app)


def _auth_header(client: TestClient, username: str = "manager") -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": "AquaSentinel@2026"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_isolated_station(
    code: str,
    *,
    extraction_mcm: float | None = 80.0,
    extractable_mcm: float | None = 100.0,
    stage_pct: float | None = None,
):
    from app.db.session import get_session_factory
    from app.models.domain import AssessmentUnit, Station

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        au_id = None
        if extraction_mcm is not None or extractable_mcm is not None or stage_pct is not None:
            au = AssessmentUnit(
                unit_code=f"UNIT-{code}",
                state="Maharashtra",
                district="Nagpur",
                taluka="TestTaluka",
                annual_extraction_mcm=extraction_mcm,
                annual_extractable_resource_mcm=extractable_mcm,
                stage_of_extraction_pct=stage_pct,
                official_category="UNKNOWN",
                assessment_year=2025,
                source_name="Test CGWB Record",
            )
            db.add(au)
            db.flush()
            au_id = au.id

        st = Station(
            station_code=code,
            name=f"Station {code}",
            state="Maharashtra",
            district="Nagpur",
            taluka="TestTaluka",
            latitude=21.15,
            longitude=79.08,
            well_depth_m=55.0,
            assessment_unit_id=au_id,
            aquifer_type="Deccan Trap Basalt",
            specific_yield=0.02,
            watch_threshold_m=12.0,
            warning_threshold_m=15.0,
            critical_threshold_m=18.0,
            emergency_threshold_m=22.0,
        )
        db.add(st)
        db.commit()


def test_telemetry_changes_slope_and_recharge_indices(tmp_path):
    """Changing QC-valid telemetry changes water_table_slope and daily/seasonal recharge indices dynamically."""
    with _build_client(tmp_path) as client:
        code = "TEST-SLOPE-01"
        _create_isolated_station(code)
        hdr = _auth_header(client, "manager")

        # Phase 1: 20 days of steady depletion (+0.12 m/day) -> positive slope, zero recharge
        start = datetime(2026, 10, 1, 0, 0, tzinfo=timezone.utc)
        depletion_readings = []
        for i in range(80):  # 20 days * 4 readings/day (6h cadence)
            depth = 10.0 + 0.03 * i  # +0.12 m/day
            depletion_readings.append(
                {
                    "station_id": code,
                    "timestamp": (start + timedelta(hours=6 * i)).isoformat(),
                    "water_level_depth_m": round(depth, 3),
                    "discharge_lps": 3.5,
                    "rainfall_mm": 0.0,
                }
            )
        r1 = client.post(
            "/api/v1/telemetry/ingest",
            headers=hdr,
            json={"readings": depletion_readings, "run_downstream_pipeline": False},
        )
        assert r1.status_code == 200, r1.text

        res1 = client.get(f"/api/v1/stations/{code}/analytics")
        assert res1.status_code == 200, res1.text
        d1 = res1.json()
        assert d1["data_status"] == "OK"
        assert d1["trends"]["weekly_slope_m_per_day"] > 0.08
        assert d1["trends"]["monthly_slope_m_per_day"] > 0.08
        assert d1["aquifer_risk"]["rapid_depletion_trend"] is True
        assert d1["recharge"]["daily_recharge_index"] == 0.0
        assert d1["recharge"]["seasonal_recharge_index"] == 0.0

        # Phase 2: Ingest immediate heavy rainfall + genuine recovery without server restart
        recharge_readings = []
        last_depth = depletion_readings[-1]["water_level_depth_m"]
        rec_start = start + timedelta(hours=6 * 80)
        for j in range(28):  # 7 days of genuine recovery (-0.24 m/day)
            depth = max(8.0, last_depth - 0.06 * (j + 1))
            recharge_readings.append(
                {
                    "station_id": code,
                    "timestamp": (rec_start + timedelta(hours=6 * j)).isoformat(),
                    "water_level_depth_m": round(depth, 3),
                    "discharge_lps": 0.2,
                    "rainfall_mm": 12.0 if j % 4 == 0 else 0.0,
                }
            )
        r2 = client.post(
            "/api/v1/telemetry/ingest",
            headers=hdr,
            json={"readings": recharge_readings, "run_downstream_pipeline": False},
        )
        assert r2.status_code == 200, r2.text

        res2 = client.get(f"/api/v1/stations/{code}/analytics")
        assert res2.status_code == 200, res2.text
        d2 = res2.json()
        assert d2["trends"]["weekly_slope_m_per_day"] < -0.15
        assert d2["aquifer_risk"]["rapid_depletion_trend"] is False
        assert d2["recharge"]["daily_recharge_index"] > 0.0
        assert d2["recharge"]["seasonal_recharge_index"] > 0.0
        assert d2["recharge"]["measured_water_table_rise_m_90d"] > 0.0


def test_lagged_rainfall_correlation_positive_at_expected_lag():
    """Correlated rainfall + delayed water-table rise produces positive correlation at exact lag."""
    from app.services.hydrology.analytics import _best_lag_rainfall_correlation

    daily_depths = {}
    daily_rain = {}
    depth = 12.0
    rain_days = {5, 14, 23, 32, 40}
    rise_days = {d + 2 for d in rain_days}  # exact 2-day percolation lag

    base = datetime(2026, 7, 1, tzinfo=timezone.utc)
    for d_idx in range(50):
        day_str = (base + timedelta(days=d_idx)).date().isoformat()
        rain = 42.0 if d_idx in rain_days else 0.0
        if d_idx in rise_days:
            depth -= 0.45  # aquifer rises toward surface (mbgl decreases)
        else:
            depth += 0.03  # gradual baseflow recession
        daily_rain[day_str] = rain
        daily_depths[day_str] = round(depth, 4)

    r, lag = _best_lag_rainfall_correlation(daily_depths, daily_rain, max_lag_days=14)
    assert r is not None and r > 0.85, f"Expected strong positive rainfall correlation, got r={r}"
    assert lag == 2, f"Expected lag=2 days, got lag={lag}"


def test_cgwb_stage_thresholds_and_missing_inputs(tmp_path):
    """Stage thresholds 60/80/95/110 map to Safe/Semi-Critical/Critical/Over-Exploited, missing flagged cleanly."""
    from app.services.hydrology.analytics import _build_extraction_block, classify_extraction_stage

    assert classify_extraction_stage(60.0) == "Safe"
    assert classify_extraction_stage(80.0) == "Semi-Critical"
    assert classify_extraction_stage(95.0) == "Critical"
    assert classify_extraction_stage(110.0) == "Over-Exploited"
    assert classify_extraction_stage(None) == "UNKNOWN"

    with _build_client(tmp_path):
        from app.db.session import get_session_factory
        from app.models.domain import Station
        from sqlalchemy import select

        cases = [
            ("TEST-STG-60", 60.0, 100.0, "Safe"),
            ("TEST-STG-80", 80.0, 100.0, "Semi-Critical"),
            ("TEST-STG-95", 95.0, 100.0, "Critical"),
            ("TEST-STG-110", 110.0, 100.0, "Over-Exploited"),
        ]
        for code, ext_mcm, rech_mcm, _ in cases:
            _create_isolated_station(code, extraction_mcm=ext_mcm, extractable_mcm=rech_mcm)
        _create_isolated_station("TEST-STG-NONE", extraction_mcm=None, extractable_mcm=None, stage_pct=None)

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            for code, ext_mcm, _, expected_cat in cases:
                st = db.execute(select(Station).where(Station.station_code == code)).scalar_one()
                block = _build_extraction_block(db, st, persist=False)
                assert block["stage_of_extraction_pct"] == ext_mcm
                assert block["extraction_category"] == expected_cat

            st_missing = db.execute(select(Station).where(Station.station_code == "TEST-STG-NONE")).scalar_one()
            missing_block = _build_extraction_block(db, st_missing, persist=False)
            assert missing_block["stage_of_extraction_pct"] is None
            assert missing_block["extraction_category"] == "UNKNOWN"
            assert missing_block["data_status"] == "INSUFFICIENT_DATA"


def test_faulty_sensor_spike_excluded_from_analytics(tmp_path):
    """A faulty sensor spike in raw telemetry is filtered by QC and never corrupts recharge/slope analytics."""
    with _build_client(tmp_path) as client:
        code = "TEST-SPIKE-01"
        _create_isolated_station(code)
        hdr = _auth_header(client, "manager")

        start = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
        readings = []
        for i in range(40):  # 10 days stable at ~12.0 m_bgl with one huge +35m spike
            depth = 12.0 + (0.01 if i % 2 == 0 else -0.01)
            if i == 25:
                depth = 47.0  # +35m implausible single-reading sensor spike
            readings.append(
                {
                    "station_id": code,
                    "timestamp": (start + timedelta(hours=6 * i)).isoformat(),
                    "water_level_depth_m": depth,
                    "discharge_lps": 1.0,
                    "rainfall_mm": 0.0,
                }
            )

        ing = client.post(
            "/api/v1/telemetry/ingest",
            headers=hdr,
            json={"readings": readings, "run_downstream_pipeline": False},
        )
        assert ing.status_code == 200, ing.text

        res = client.get(f"/api/v1/stations/{code}/analytics")
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["qc_pipeline"]["faults_excluded_count"] >= 1
        assert abs(data["latest_valid_depth_m"] - 12.0) < 0.2
        assert abs(data["trends"]["weekly_slope_m_per_day"]) < 0.05
        assert data["recharge"]["estimated_wtf_recharge_mm_90d"] < 2.0


def test_live_station_analytics_api_endpoint_non_mocked(tmp_path):
    """GET /api/v1/stations/{station_code}/analytics flags insufficient data cleanly, then computes real analytics on ingest."""
    with _build_client(tmp_path) as client:
        # Unpopulated DB handles insufficient data honestly
        empty_res = client.get("/api/v1/stations/NGP-NAG-01/analytics")
        assert empty_res.status_code == 200, empty_res.text
        assert empty_res.json()["data_status"] == "INSUFFICIENT_VALID_DATA"

        # Ingest real sequential readings with rainfall and immediately verify recalculated JSON
        mgr_hdr = _auth_header(client, "manager")
        start = datetime(2026, 9, 1, 0, 0, tzinfo=timezone.utc)
        readings = []
        for i in range(96):  # 24 days at 6h cadence
            depth = 14.5 - 0.02 * i if i >= 48 else 13.6 + 0.02 * i
            readings.append(
                {
                    "station_id": "NGP-NAG-01",
                    "timestamp": (start + timedelta(hours=6 * i)).isoformat(),
                    "water_level_depth_m": round(depth, 3),
                    "discharge_lps": 2.0,
                    "rainfall_mm": 14.0 if i in (40, 44, 48, 52) else 0.0,
                }
            )
        ing = client.post(
            "/api/v1/telemetry/ingest",
            headers=mgr_hdr,
            json={"readings": readings, "run_downstream_pipeline": True},
        )
        assert ing.status_code == 200, ing.text

        res = client.get("/api/v1/stations/NGP-NAG-01/analytics")
        assert res.status_code == 200, res.text
        body = res.json()

        assert body["data_status"] == "OK"
        assert body["qc_only"] is True
        assert body["valid_points"] >= 20
        assert body["last_updated"]
        assert body["station"]["station_code"] == "NGP-NAG-01"
        assert "daily_recharge_index" in body["recharge"]
        assert "seasonal_recharge_index" in body["recharge"]
        assert "weekly_slope_m_per_day" in body["trends"]
        assert "monthly_slope_m_per_day" in body["trends"]
        assert "rainfall_correlation_r" in body["recharge"]
        assert body["extraction"]["stage_of_extraction_pct"] is not None
        assert body["extraction"]["extraction_category"] in {"Safe", "Semi-Critical", "Critical", "Over-Exploited"}
        assert "rapid_depletion_trend" in body["aquifer_risk"]
        assert len(body["daily_series"]) > 0
        assert "water_table_rise_m" in body["daily_series"][0]
        assert "daily_recharge_index" in body["daily_series"][0]

        # Confirm exports include real computed hydrology columns
        hdr = _auth_header(client, "policymaker")
        csv_res = client.get("/api/v1/analytics/exports/stations.csv", headers=hdr)
        assert csv_res.status_code == 200
        assert "cgwb_category" in csv_res.text
        assert "water_table_slope_m_per_day" in csv_res.text
        assert "NGP-NAG-01" in csv_res.text

        pdf_res = client.get("/api/v1/analytics/exports/station/NGP-NAG-01.pdf", headers=hdr)
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")
