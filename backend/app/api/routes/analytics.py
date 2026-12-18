"""Analytics, forecasting comparison, policy RAG, simulation, crisis replay, and CSV/PDF export routes."""

import json
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import RoleName, get_optional_user, require_roles
from app.db.session import get_db
from app.models.domain import (
    EvaluationRun,
    ModelRegistry,
    PolicyChunk,
    PolicyDocument,
    Station,
    User,
)
from app.services.decision_support.policymaker_brief import build_policymaker_decision_brief
from app.services.decision_support.water_manager_ops import build_water_manager_workspace
from app.services.drought.drought_engine import get_drought_overview, predict_drought_scenario
from app.services.evaluation.replay_engine import SCENARIO_DEFINITIONS, run_replay_evaluation
from app.services.forecasting.forecaster import load_model_bundle, refresh_station_forecasts
from app.services.hydrology.analytics import compute_station_hydrology
from app.services.interventions.simulator import run_what_if_simulation
from app.services.policy_rag.rag_engine import PolicyRAGEngine
from app.services.reporting.reports import (
    export_district_priority_csv,
    export_qc_audit_csv,
    export_stations_csv,
    export_tickets_csv,
    generate_district_pdf_report,
    generate_station_pdf_report,
)
from app.services.research.researcher_workspace import (
    compute_holdout_actual_vs_predicted,
    export_research_dataset_csv,
    get_research_datasets,
)

router = APIRouter(prefix="/analytics", tags=["Analytics, Forecasting, RAG & Exports"])


class PolicyQueryRequest(BaseModel):
    query: str = Field(..., min_length=3)
    risk_level: str = "CRITICAL"
    aquifer_type: str = "Deccan Basalt"
    top_k: int = 4


class SimulationRequest(BaseModel):
    station_code: str
    scenario_name: str = "Nagpur Demand + MAR Intervention"
    extraction_reduction_pct: float = 20.0
    rainwater_harvesting_mm: float = 80.0
    artificial_recharge_pct: float = 30.0
    micro_irrigation_pct: float = 35.0
    conservation_campaign_pct: float = 25.0
    duration_days: int = 180
    budget_lakhs_inr: float = 18.0


class ReplayRequest(BaseModel):
    scenario_id: str = "combined_fault_and_depletion"
    station_code: str = "UNSEEN-STAGE-01"


@router.get("/overview")
def overview_kpis(db: Session = Depends(get_db)):
    from app.models.domain import Alert, OfficerTicket, QCEvent, RiskAssessment, ValidatedReading

    stations = db.execute(select(Station)).scalars().all()
    alerts = db.execute(select(Alert)).scalars().all()
    tickets = db.execute(select(OfficerTicket)).scalars().all()
    ev_runs = db.execute(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(10)).scalars().all()
    valid_cnt = len(db.execute(select(ValidatedReading.id).where(ValidatedReading.qc_status == "VALID")).scalars().all())
    fault_cnt = len(db.execute(select(QCEvent.id).where(QCEvent.event_category.in_(["SENSOR_FAULT", "COMBINED"]))).scalars().all())
    risk_rows = db.execute(select(RiskAssessment).order_by(RiskAssessment.assessed_at.desc())).scalars().all()

    latest_risk_by_st: Dict[str, RiskAssessment] = {}
    for r in risk_rows:
        if r.station_id not in latest_risk_by_st:
            latest_risk_by_st[r.station_id] = r

    risk_dist: Dict[str, int] = {"NORMAL": 0, "WATCH": 0, "WARNING": 0, "CRITICAL": 0, "EMERGENCY": 0}
    for r in latest_risk_by_st.values():
        risk_dist[r.depletion_risk_level] = risk_dist.get(r.depletion_risk_level, 0) + 1

    return {
        "total_stations": len(stations),
        "valid_readings_count": valid_cnt,
        "sensor_faults_filtered": fault_cnt,
        "active_alerts": sum(1 for a in alerts if a.status not in {"RESOLVED", "CLOSED"}),
        "critical_emergency_stations": risk_dist.get("CRITICAL", 0) + risk_dist.get("EMERGENCY", 0),
        "open_tickets": sum(1 for t in tickets if t.status != "CLOSED"),
        "closed_tickets": sum(1 for t in tickets if t.status == "CLOSED"),
        "risk_distribution": risk_dist,
        "recent_evaluation_runs": [
            {
                "id": e.id,
                "run_type": e.run_type,
                "input_source": e.input_source,
                "faults_filtered": e.faults_filtered,
                "depletion_breaches": e.depletion_breaches_detected,
                "total_latency_ms": e.total_latency_ms,
                "within_60s_sla": e.within_60s_sla,
                "created_at": e.created_at.isoformat(),
            }
            for e in ev_runs
        ],
    }


@router.get("/forecast-metrics")
def get_forecast_metrics():
    settings = get_settings()
    bundle = load_model_bundle()
    csv_path = settings.DATA_DIR / "processed" / "forecast_metrics.csv"
    rows = pd.read_csv(csv_path).to_dict(orient="records") if csv_path.exists() else []
    return {
        "models_loaded": bundle.get("loaded", False),
        "summary": bundle.get("summary", {}),
        "comparison_table": rows,
    }


@router.post("/forecasts/{station_code}/refresh")
def refresh_forecasts_endpoint(
    station_code: str,
    model_choice: Optional[str] = None,
    db: Session = Depends(get_db),
):
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {station_code} not found")
    res = refresh_station_forecasts(db, st, model_choice=model_choice, persist=True)
    db.commit()
    return res


@router.get("/recharge/{station_code}")
def get_station_recharge(station_code: str, db: Session = Depends(get_db)):
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {station_code} not found")
    return compute_station_hydrology(db, st, persist=False)


@router.get("/policy/documents")
def list_policy_documents(db: Session = Depends(get_db)):
    docs = db.execute(select(PolicyDocument)).scalars().all()
    if not docs:
        PolicyRAGEngine().index_policy_corpus(db)
        db.commit()
        docs = db.execute(select(PolicyDocument)).scalars().all()
    return [
        {
            "id": d.id,
            "doc_key": d.doc_key,
            "title": d.title,
            "issuing_authority": d.issuing_authority,
            "document_date": d.document_date,
            "version": d.version,
            "source_url": d.source_url,
            "region_scope": d.region_scope,
            "total_pages": d.total_pages,
            "is_verified": d.is_verified,
        }
        for d in docs
    ]


@router.post("/policy/retrieve")
def query_policy_rag(payload: PolicyQueryRequest, db: Session = Depends(get_db)):
    rag = PolicyRAGEngine()
    hits = rag.retrieve_grounded_evidence(
        db,
        query_text=payload.query,
        risk_level=payload.risk_level,
        aquifer_type=payload.aquifer_type,
        top_k=payload.top_k,
    )
    db.commit()
    return {"query": payload.query, "citations": hits}


@router.post("/simulate")
def simulate_policy_endpoint(
    payload: SimulationRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    st = db.execute(select(Station).where(Station.station_code == payload.station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {payload.station_code} not found")
    try:
        res = run_what_if_simulation(
            db,
            station=st,
            scenario_name=payload.scenario_name,
            extraction_reduction_pct=payload.extraction_reduction_pct,
            rainwater_harvesting_mm=payload.rainwater_harvesting_mm,
            artificial_recharge_pct=payload.artificial_recharge_pct,
            micro_irrigation_pct=payload.micro_irrigation_pct,
            conservation_campaign_pct=payload.conservation_campaign_pct,
            duration_days=payload.duration_days,
            budget_lakhs_inr=payload.budget_lakhs_inr,
            user_id=current_user.id if current_user else None,
        )
        db.commit()
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/replay/scenarios")
def list_replay_scenarios():
    return {"scenarios": SCENARIO_DEFINITIONS}


@router.post("/replay/run")
def run_replay_endpoint(
    payload: ReplayRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    res = run_replay_evaluation(db, scenario_id=payload.scenario_id)
    db.commit()
    return res


@router.get("/evaluation/reports")
def get_evaluation_artifacts():
    settings = get_settings()
    ev_dir = settings.DATA_DIR / "evaluation"
    out: Dict[str, Any] = {}
    for fname in ("evaluation_results.json", "latency_report.json"):
        p = ev_dir / fname
        if p.exists():
            out[fname] = json.loads(p.read_text(encoding="utf-8"))
    qc_csv = ev_dir / "qc_ablation_report.csv"
    if qc_csv.exists():
        out["qc_ablation_report"] = pd.read_csv(qc_csv).to_dict(orient="records")
    return out


# ---------------- CSV / PDF Exports ----------------


@router.get("/exports/stations.csv")
def download_stations_csv(db: Session = Depends(get_db)):
    csv_txt = export_stations_csv(db)
    return Response(
        content=csv_txt,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=aquasentinel_stations.csv"},
    )


@router.get("/exports/qc-audit.csv")
def download_qc_csv(station_code: Optional[str] = None, db: Session = Depends(get_db)):
    csv_txt = export_qc_audit_csv(db, station_code=station_code)
    return Response(
        content=csv_txt,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=aquasentinel_qc_audit.csv"},
    )


@router.get("/exports/tickets.csv")
def download_tickets_csv(db: Session = Depends(get_db)):
    csv_txt = export_tickets_csv(db)
    return Response(
        content=csv_txt,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=aquasentinel_officer_tickets.csv"},
    )


@router.get("/policymaker/brief")
def policymaker_decision_brief(district: Optional[str] = None, db: Session = Depends(get_db)):
    return build_policymaker_decision_brief(db, district=district)


@router.get("/water-manager/workspace")
def water_manager_workspace_endpoint(district: Optional[str] = None, db: Session = Depends(get_db)):
    return build_water_manager_workspace(db, district=district)


@router.get("/researcher/datasets")
def researcher_datasets_endpoint(
    station_code: str,
    qc_status: Optional[str] = None,
    limit: int = Query(default=240, le=2000),
    db: Session = Depends(get_db),
):
    try:
        return get_research_datasets(db, station_code, qc_status=qc_status, limit=limit)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/researcher/actual-vs-predicted")
def researcher_actual_vs_predicted_endpoint(
    station_code: str,
    horizon: str = Query(default="7d"),
):
    try:
        return compute_holdout_actual_vs_predicted(station_code, horizon=horizon)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/exports/research-dataset.csv")
def download_research_dataset_csv(
    station_code: str,
    dataset: str = Query(default="validated_hydromet"),
    horizon: str = Query(default="7d"),
    db: Session = Depends(get_db),
):
    try:
        fname, csv_txt = export_research_dataset_csv(db, station_code, dataset_kind=dataset, horizon=horizon)
        return Response(
            content=csv_txt,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={fname}"},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/exports/district-priority.csv")
def download_district_priority_csv(district: Optional[str] = None, db: Session = Depends(get_db)):
    csv_txt = export_district_priority_csv(db, district=district)
    return Response(
        content=csv_txt,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=aquasentinel_district_priority_villages.csv"},
    )


@router.get("/exports/district-brief.pdf")
def download_district_pdf(district: Optional[str] = None, db: Session = Depends(get_db)):
    pdf_bytes = generate_district_pdf_report(db, district=district)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=aquasentinel_district_brief.pdf"},
    )


@router.get("/exports/station/{station_code}.pdf")
def download_station_pdf(station_code: str, db: Session = Depends(get_db)):
    try:
        pdf_bytes = generate_station_pdf_report(db, station_code)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={station_code}_dossier.pdf"},
    )


class DroughtPredictRequest(BaseModel):
    district: str = "Nagpur"
    rainfall_mm: float = Field(default=65.0, ge=0.0, le=1500.0)
    soil_moisture_0_10: float = Field(default=0.22, ge=0.02, le=0.6)
    ndvi: float = Field(default=0.31, ge=-0.2, le=1.0)
    mean_temp_c: float = Field(default=34.0, ge=10.0, le=52.0)
    et_mean_mm: float = Field(default=9.5, ge=0.0, le=40.0)
    month: int = Field(default=6, ge=1, le=12)


@router.get("/drought/overview")
def drought_detection_overview(
    district: str = Query(default="All Districts"),
    start_year: Optional[int] = Query(default=None),
    end_year: Optional[int] = Query(default=None),
):
    try:
        return get_drought_overview(district=district, start_year=start_year, end_year=end_year)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/drought/predict")
def drought_detection_predict(payload: DroughtPredictRequest):
    try:
        return predict_drought_scenario(
            district=payload.district,
            rainfall_mm=payload.rainfall_mm,
            soil_moisture_0_10=payload.soil_moisture_0_10,
            ndvi=payload.ndvi,
            mean_temp_c=payload.mean_temp_c,
            et_mean_mm=payload.et_mean_mm,
            month=payload.month,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
