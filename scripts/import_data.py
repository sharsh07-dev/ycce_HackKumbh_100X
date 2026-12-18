"""Bootstrap AquaSentinel AI database with Nagpur/Vidarbha 10-year calibrated history, QC, hydrology, forecasts & policy RAG."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.db.base import Base
from app.db.seed import seed_core_entities
from app.db.session import get_engine, session_scope
from app.models.domain import HydrometObservation, Station
from app.schemas.telemetry import StationFivePointAssessment
from app.services.alerts.multilingual import dispatch_multilingual_alerts
from app.services.decision_support.crisis_engine import evaluate_crisis_and_generate_alert
from app.services.forecasting.forecaster import refresh_station_forecasts, sync_model_registry_db
from app.services.governance.workflow import create_or_update_ticket_for_alert
from app.services.hydrology.analytics import compute_station_hydrology
from app.services.ingestion.pipeline import ingest_and_qc_batch
from app.services.policy_rag.rag_engine import PolicyRAGEngine


def bootstrap_database(recent_days: int = 120) -> None:
    Base.metadata.create_all(bind=get_engine())
    csv_6h = PROJECT_ROOT / "data" / "processed" / "nagpur_10yr_6hourly.csv"
    if not csv_6h.exists():
        from scripts.generate_benchmark_dataset import generate_10yr_dataset
        generate_10yr_dataset(
            csv_6h,
            PROJECT_ROOT / "data" / "processed" / "nagpur_10yr_daily.csv",
        )

    df = pd.read_csv(csv_6h)
    df["ts_dt"] = pd.to_datetime(df["timestamp"], utc=True)
    cutoff = df["ts_dt"].max() - pd.Timedelta(days=recent_days)
    recent_df = df[df["ts_dt"] >= cutoff].drop(columns=["ts_dt"])

    # Also compute 10-year batch QC summary stats cleanly over full CSV without bloating SQLite row-by-row if rapid
    print(f"Bootstrapping database with recent {recent_days}-day 6-hourly stream ({len(recent_df)} rows across 12 stations)...")

    with session_scope() as db:
        seed_res = seed_core_entities(db)
        print("Core entities:", seed_res)
        rag = PolicyRAGEngine()
        rag_res = rag.index_policy_corpus(db)
        print("Policy RAG corpus:", rag_res)
        reg_cnt = sync_model_registry_db(db)
        print("Model registry synced:", reg_cnt)

        rows = recent_df.to_dict(orient="records")
        qc_out = ingest_and_qc_batch(
            db,
            rows,
            source="nagpur_10yr_calibrated_benchmark",
            eval_now=datetime(2026, 12, 19, tzinfo=timezone.utc),
        )
        print(f"Ingested raw={qc_out['raw_inserted']}, valid={qc_out['valid_readings']}, faults={qc_out['faults_filtered']}")

        for st_code, summary_dict in qc_out["station_summaries"].items():
            st = db.execute(select(Station).where(Station.station_code == st_code)).scalar_one()
            hydro = compute_station_hydrology(db, st, persist=True)
            fc = refresh_station_forecasts(db, st, persist=True)
            five_pt = StationFivePointAssessment(**summary_dict)
            crisis = evaluate_crisis_and_generate_alert(db, st, five_pt, hydro, fc, rag_engine=rag)
            if crisis["alert_id"] and crisis["alert_category"] != "SENSOR_FAULT":
                from app.models.domain import Alert
                al = db.get(Alert, crisis["alert_id"])
                if al:
                    tkt = create_or_update_ticket_for_alert(db, station=st, alert=al)
                    dispatch_multilingual_alerts(
                        db,
                        station=st,
                        alert=al,
                        ticket_id=tkt.id,
                        depth_m=five_pt.latest_valid_depth_m or 0.0,
                        forecasts=fc,
                        faults_filtered=five_pt.sensor_fault_count,
                        citations=crisis["policy_citations"],
                    )
        print("Bootstrap completed successfully.")


if __name__ == "__main__":
    bootstrap_database(recent_days=120)
