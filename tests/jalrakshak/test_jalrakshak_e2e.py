"""End-to-end automated acceptance tests for VIDARBHA JALRAKSHAK (Section 19 Tests A-H)."""

from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.seed import seed_core_entities  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
import app.models  # noqa: E402
from app.models.domain import AuditLog, User  # noqa: E402
from app.models.jalrakshak import (  # noqa: E402
    DataSource,
    DroughtAlert,
    DroughtForecast,
    EnvironmentalFeature,
    JalrakshakIntervention,
    ProcessedObservation,
    RawObservation,
)
from app.services.jalrakshak.features import build_district_features  # noqa: E402
from app.services.jalrakshak.geography import VIDARBHA_DISTRICTS, seed_vidarbha_geography_and_sources  # noqa: E402
from app.services.jalrakshak.ingestion import sync_data_source  # noqa: E402
from app.services.jalrakshak.ml import (  # noqa: E402
    generate_forecast_for_district,
    train_jalrakshak_models,
)
from app.services.jalrakshak.planning import create_alert_from_forecast_if_needed  # noqa: E402


@pytest.fixture(scope="module")
def test_ctx():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "jalrakshak_test.db"
        engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        Base.metadata.create_all(bind=engine)

        def override_get_db():
            db = TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        fastapi_app.dependency_overrides[get_db] = override_get_db
        with TestingSessionLocal() as db:
            seed_core_entities(db)
            seed_vidarbha_geography_and_sources(db)
            db.commit()

        client = TestClient(fastapi_app)
        login_res = client.post("/api/v1/auth/dev-quick-login", json={"username": "policymaker"})
        assert login_res.status_code == 200, login_res.text
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        yield TestingSessionLocal, client, headers
        fastapi_app.dependency_overrides.clear()


def test_a_public_ingestion_and_failed_source_handling(test_ctx):
    SessionLocal, client, headers = test_ctx
    with SessionLocal() as db:
        # 1. All 11 Vidarbha districts & 7 sources seeded
        r_dist = client.get("/api/v1/locations/districts")
        assert r_dist.status_code == 200
        assert r_dist.json()["count"] == len(VIDARBHA_DISTRICTS) == 11

        # 2. Genuine CHIRPS+MODIS+GLDAS archive ingestion across all 11 districts
        res_arch = sync_data_source(db, "integrated_chirps_modis_gldas", trigger_type="pytest")
        assert res_arch["status"] == "SUCCEEDED"
        assert res_arch["records_cleaned"] > 5000

        # 3. Simulated upstream failure NEVER fabricates replacement observations
        before_cnt = db.query(ProcessedObservation).count()
        res_fail = client.post(
            "/api/v1/data-sources/nasa_power/sync",
            json={"simulate_failure": True},
            headers=headers,
        )
        assert res_fail.status_code == 200
        assert res_fail.json()["status"] == "FAILED"
        after_cnt = db.query(ProcessedObservation).count()
        assert after_cnt == before_cnt

        src = db.execute(select(DataSource).where(DataSource.source_key == "nasa_power")).scalar_one()
        assert src.status == "FAILED"
        assert "no fallback data fabricated" in src.error_details

        # 4. Unconfigured keyed source reports AUTH_REQUIRED cleanly
        res_imd = client.post("/api/v1/data-sources/imd_india/sync", json={}, headers=headers)
        assert res_imd.status_code == 200
        assert res_imd.json()["status"] == "FAILED"

        # 5. Manual CSV ingestion workflow (GSDA / WRIS)
        csv_body = (
            "district,station_code,date,variable,value,unit\n"
            "Yavatmal,YAV-TEST-01,2024-06-01,groundwater_depth_m_bgl,14.8,m_bgl\n"
            "Yavatmal,YAV-TEST-01,2024-06-02,groundwater_depth_m_bgl,-999.0,m_bgl\n"
        ).encode("utf-8")
        res_up = client.post(
            "/api/v1/data-sources/gsda_wris_groundwater/upload",
            files={"file": ("gsda_sample.csv", io.BytesIO(csv_body), "text/csv")},
            headers=headers,
        )
        assert res_up.status_code == 200
        assert res_up.json()["records_cleaned"] == 1
        assert res_up.json()["records_rejected"] == 1


def test_b_chronological_model_training(test_ctx):
    SessionLocal, client, _ = test_ctx
    with SessionLocal() as db:
        feat_res = build_district_features(db)
        assert feat_res["districts_processed"] == 11

        tr = train_jalrakshak_models(db, horizons=[30, 60, 90, 180], rebuild_features=False)
        assert tr["status"] == "SUCCEEDED"
        assert tr["models_trained"] >= 8

        # Honest metrics & baseline comparison endpoint
        perf = client.get("/api/v1/models/performance?target_type=agricultural&horizon_days=30&district_name=ALL")
        assert perf.status_code == 200
        evals = perf.json()["evaluations"]
        algs = {e["algorithm"] for e in evals}
        assert {"xgboost", "random_forest", "climatology", "persistence"}.issubset(algs)
        for e in evals:
            if e["algorithm"] in ("xgboost", "random_forest"):
                assert e["f1_score"] is not None
                assert e["mae"] is not None
                assert e["rmse"] is not None


def test_c_d_e_f_distinct_multi_horizon_and_shap(test_ctx):
    SessionLocal, client, _ = test_ctx
    with SessionLocal() as db:
        f30 = generate_forecast_for_district(db, district_name="Yavatmal", horizon_days=30, auto_create_alerts=False)
        f60 = generate_forecast_for_district(db, district_name="Yavatmal", horizon_days=60, auto_create_alerts=False)
        f90 = generate_forecast_for_district(db, district_name="Yavatmal", horizon_days=90, auto_create_alerts=False)
        f180 = generate_forecast_for_district(db, district_name="Yavatmal", horizon_days=180, auto_create_alerts=False)

        # Test C: 30d prediction attributes & provenance
        assert f30.horizon_days == 30
        assert f30.data_sufficiency_status == "SUFFICIENT"
        assert f30.input_data_cutoff != ""
        assert f30.is_seasonal_outlook is False

        # Test D: 60d prediction is strictly separate (distinct window & model, not 2*30d)
        assert f60.forecast_window_start > f30.forecast_window_end
        assert f60.model_id != f30.model_id
        assert f60.probability != round(min(1.0, f30.probability * 2), 4)

        # Test E: 90d & 180d seasonal probabilistic outlooks
        assert f90.is_seasonal_outlook is True
        assert f180.is_seasonal_outlook is True
        assert "Seasonal" in f90.horizon_label

        # Test F: Explainability (TreeSHAP + EN/HI/MR narratives)
        assert len(f60.shap_factors) >= 2
        assert all("shap_contribution" in x and "value" in x for x in f60.shap_factors)
        assert "Yavatmal" in f60.explanation_en
        assert "Yavatmal" in f60.explanation_hi
        assert "Yavatmal" in f60.explanation_mr

        cmp_res = client.get("/api/v1/forecasts/compare?district=Yavatmal")
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["horizons"]) >= 4


def test_g_early_warning_and_audit_lifecycle(test_ctx):
    SessionLocal, client, headers = test_ctx
    with SessionLocal() as db:
        fc = db.execute(
            select(DroughtForecast).where(DroughtForecast.district_name == "Yavatmal", DroughtForecast.horizon_days == 60)
        ).scalars().first()
        assert fc is not None
        # Trigger a threshold-crossing forecast evaluation for alert workflow check
        fc.risk_category = "High Risk"
        fc.probability = 0.74
        db.commit()

        alert = create_alert_from_forecast_if_needed(db, fc, force_trigger=True)
        assert alert is not None
        assert alert.status == "NEW"

        # Attempting to resolve WITHOUT field inspection remarks must fail (400)
        r_bad = client.post(
            f"/api/v1/alerts/{alert.id}/acknowledge",
            json={"status": "RESOLVED", "feedback_notes": ""},
            headers=headers,
        )
        assert r_bad.status_code == 400

        # Acknowledge & Resolve WITH remarks succeeds and writes audit log
        r_ok = client.post(
            f"/api/v1/alerts/{alert.id}/acknowledge",
            json={"status": "RESOLVED", "feedback_notes": "Inspected check dam desilting & farm pond lining"},
            headers=headers,
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "RESOLVED"

        logs = db.execute(select(AuditLog).where(AuditLog.entity_id == alert.id)).scalars().all()
        assert len(logs) >= 2


def test_h_data_quality_abstention_on_insufficient_features(test_ctx):
    SessionLocal, _, _ = test_ctx
    with SessionLocal() as db:
        # Sentinel check from Test A CSV upload: -999.0 stored in RawObservation as MISSING_SENTINEL & never zeroed in Processed
        bad_raw = db.execute(
            select(RawObservation).where(
                RawObservation.source_key == "gsda_wris_groundwater",
                RawObservation.observation_date == "2024-06-02",
            )
        ).scalar_one()
        assert bad_raw.quality_flag == "MISSING_SENTINEL"

        # Simulate severely incomplete district feature snapshot -> forecaster MUST abstain instead of inventing values
        ef = db.execute(
            select(EnvironmentalFeature)
            .where(EnvironmentalFeature.district_name == "Washim")
            .order_by(EnvironmentalFeature.feature_date.desc())
        ).scalars().first()
        orig_comp = ef.data_completeness_pct
        ef.data_completeness_pct = 20.0
        ef.missing_flags = ["RAINFALL_UNAVAILABLE", "SOIL_MOISTURE_UNAVAILABLE"]
        db.commit()

        fc_abstain = generate_forecast_for_district(db, district_name="Washim", horizon_days=30, auto_create_alerts=False)
        assert fc_abstain.data_sufficiency_status == "INSUFFICIENT_DATA"
        assert fc_abstain.risk_category == "Insufficient Data"

        # Restore
        ef.data_completeness_pct = orig_comp
        db.commit()
