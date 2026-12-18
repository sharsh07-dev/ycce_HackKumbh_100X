"""Decoupled Fault & Depletion Scenario Injector + Crisis Replay Studio Evaluator.

INVARIANT: The fault generator produces labeled ground-truth test streams WITHOUT exposing
scenario labels, fault masks, or expected verdicts to the detection & evaluation pipeline.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.schemas.telemetry import NormalizedReading
from app.services.alerts.multilingual import dispatch_multilingual_alerts
from app.services.decision_support.crisis_engine import evaluate_crisis_and_generate_alert
from app.services.forecasting.forecaster import refresh_station_forecasts
from app.services.governance.workflow import create_or_update_ticket_for_alert
from app.services.hydrology.analytics import compute_station_hydrology
from app.services.ingestion.pipeline import ingest_and_qc_batch
from app.services.policy_rag.rag_engine import PolicyRAGEngine


SCENARIO_DEFINITIONS = [
    {"id": "isolated_spike", "label": "Isolated Sensor Spike (+9.5m)", "description": "Injects single-interval extreme transducer spike; aquifer remains healthy."},
    {"id": "sensor_drift", "label": "Transducer Calibration Drift", "description": "Injects gradual uncorroborated sensor drift while comparable peers remain flat."},
    {"id": "flatline", "label": "Stuck Sensor Flatline", "description": "Locks water level reading identically across 8 consecutive 6h intervals."},
    {"id": "missing_timestamp", "label": "Telemetry Packet Blackout / Missing Gaps", "description": "Drops 6 consecutive 6-hourly readings (36h gap) and checks explicit gap accounting."},
    {"id": "genuine_rapid_depletion", "label": "Genuine Rapid Depletion Breach", "description": "Simulates persistent multi-step pumping drawdown crossing warning & critical thresholds."},
    {"id": "combined_fault_and_depletion", "label": "Combined Sensor Fault + Genuine Depletion (Stage Test)", "description": "Injects both extreme sensor spike/sentinel fault AND genuine sustained depletion threshold breach."},
    {"id": "multi_station_regional_depletion", "label": "Multi-Station Vidarbha Drought Stress", "description": "Simulates simultaneous sustained drawdown across 3 comparable basalt stations."},
]


def generate_unseen_scenario_payload(
    scenario_id: str,
    *,
    station_code: str = "UNSEEN-STAGE-01",
    seed: int = 2026,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Generate (unlabelled_payload_rows, hidden_ground_truth_labels) independently."""
    rng = np.random.default_rng(seed)
    start = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)
    n_steps = 48  # 12 days at 6h cadence

    def _build_station_rows(code: str, base_depth: float, mode: str, lat: float, lon: float) -> tuple[list[dict], list[dict]]:
        rows = []
        truth = []
        for i in range(n_steps):
            ts = start + timedelta(hours=6 * i)
            val = base_depth + 0.04 * np.sin(i * 0.5) + float(rng.normal(0, 0.02))
            rain = 0.0
            discharge = 1.5
            gt_fault = False
            gt_depletion = False
            gt_missing = False

            if mode == "isolated_spike" and i in {26, 35}:
                val += 9.5 if i == 26 else -11.0
                gt_fault = True
            elif mode == "flatline" and 28 <= i <= 36:
                val = 11.425
                if i >= 32:  # flatline observable after >= 5 identical points
                    gt_fault = True
            elif mode == "sensor_drift" and i >= 22:
                val += 0.16 * (i - 21)
                discharge = 0.2
                gt_fault = True
            elif mode == "missing_timestamp" and 24 <= i <= 29:
                gt_missing = True
                truth.append({"station_code": code, "timestamp": ts.isoformat(), "is_fault": False, "is_depletion": False, "is_missing": True})
                continue
            elif mode == "genuine_rapid_depletion" and i >= 28:
                step_k = i - 27
                val = base_depth + 0.42 * step_k
                discharge = 7.2
                if step_k >= 3:
                    gt_depletion = True
            elif mode == "combined_fault_and_depletion":
                if i == 24:
                    val += 10.8  # injected spike fault
                    gt_fault = True
                elif i == 28:
                    val = -999.0  # injected hardware sentinel fault
                    gt_fault = True
                elif i >= 31:
                    step_k = i - 30
                    val = base_depth + 0.48 * step_k  # genuine rapid depletion crossing 15m/18m!
                    discharge = 7.8
                    if step_k >= 3:
                        gt_depletion = True

            rows.append({
                "station_id": code,
                "timestamp": ts.isoformat().replace("+00:00", "Z"),
                "water_level_depth_m": round(float(val), 3),
                "discharge_lps": discharge,
                "rainfall_mm": rain,
                "temperature_c": 31.5,
                "evapotranspiration_mm": 5.2,
                "battery_voltage": 3.58,
                "signal_csq": 19,
                "metadata": {
                    "unit": "m_bgl",
                    "timezone": "UTC",
                    "latitude": lat,
                    "longitude": lon,
                    "aquifer_type": "Deccan Basalt",
                    "specific_yield": 0.02,
                    "well_depth_m": 70.0,
                    "watch_threshold_m": 12.0,
                    "warning_threshold_m": 14.8,
                    "critical_threshold_m": 17.5,
                    "emergency_threshold_m": 21.0,
                },
                "source": "crisis_replay_stream",
            })
            truth.append({
                "station_code": code,
                "timestamp": ts.isoformat(),
                "is_fault": gt_fault,
                "is_depletion": gt_depletion,
                "is_missing": gt_missing,
            })
        return rows, truth

    if scenario_id == "multi_station_regional_depletion":
        all_rows, all_truth = [], []
        for idx, (c, lt, ln) in enumerate([
            ("UNSEEN-REG-01", 21.11, 78.98),
            ("UNSEEN-REG-02", 21.13, 79.02),
            ("UNSEEN-REG-03", 21.09, 78.95),
        ]):
            r, t = _build_station_rows(c, 12.6 + idx * 0.3, "genuine_rapid_depletion", lt, ln)
            all_rows.extend(r)
            all_truth.extend(t)
        return all_rows, all_truth

    return _build_station_rows(station_code, 12.8, scenario_id, 21.105, 78.985)


def run_replay_evaluation(
    db: Session,
    *,
    scenario_id: str,
    custom_rows: Optional[List[Dict[str, Any]]] = None,
    ground_truth: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Execute full end-to-end evaluation without exposing truth labels to detector; compute P/R/F1 & latency."""
    t0 = time.perf_counter()
    stage_ms: Dict[str, float] = {}

    if custom_rows is None:
        import uuid
        suffix = uuid.uuid4().hex[:4].upper()
        raw_rows, truth = generate_unseen_scenario_payload(scenario_id, station_code=f"REPLAY-{suffix}", seed=2026)
        if scenario_id == "multi_station_regional_depletion":
            for r in raw_rows:
                r["station_id"] = f"{r['station_id']}-{suffix}"
            for t in truth:
                t["station_code"] = f"{t['station_code']}-{suffix}"
    else:
        raw_rows = custom_rows
        truth = ground_truth or []

    # Step 1: Ensure Policy RAG corpus indexed (warm/cached)
    ts0 = time.perf_counter()
    rag = PolicyRAGEngine()
    rag.index_policy_corpus(db)
    stage_ms["policy_index_check_ms"] = round((time.perf_counter() - ts0) * 1000.0, 2)

    # Step 2: Ingestion + Normalization + 4-layer Causal QC
    ts1 = time.perf_counter()
    qc_out = ingest_and_qc_batch(db, raw_rows, source=f"replay:{scenario_id}", eval_now=datetime(2026, 12, 19, tzinfo=timezone.utc))
    stage_ms["ingest_and_qc_ms"] = round((time.perf_counter() - ts1) * 1000.0, 2)

    from sqlalchemy import select
    from app.models.domain import EvaluationRun, Station

    station_outcomes: List[Dict[str, Any]] = []
    alerts_triggered = 0
    tickets_created = 0
    forecasts_refreshed = 0
    depletion_breaches = 0

    for st_code, summary_dict in qc_out["station_summaries"].items():
        st = db.execute(select(Station).where(Station.station_code == st_code)).scalar_one()

        ts_h = time.perf_counter()
        hydro = compute_station_hydrology(db, st, persist=True)
        stage_ms[f"hydrology_{st_code}_ms"] = round((time.perf_counter() - ts_h) * 1000.0, 2)

        ts_f = time.perf_counter()
        fc = refresh_station_forecasts(db, st, persist=True)
        forecasts_refreshed += 3
        stage_ms[f"forecast_3horizons_{st_code}_ms"] = round((time.perf_counter() - ts_f) * 1000.0, 2)

        from app.schemas.telemetry import StationFivePointAssessment
        five_pt = StationFivePointAssessment(**summary_dict)

        ts_c = time.perf_counter()
        crisis = evaluate_crisis_and_generate_alert(db, st, five_pt, hydro, fc, rag_engine=rag)
        stage_ms[f"crisis_rag_{st_code}_ms"] = round((time.perf_counter() - ts_c) * 1000.0, 2)

        ticket_info = None
        notifs = []
        if five_pt.genuine_depletion_flagged or crisis["risk_level"] in {"WARNING", "CRITICAL", "EMERGENCY"}:
            depletion_breaches += 1

        if crisis["alert_id"]:
            alerts_triggered += 1
            from app.models.domain import Alert
            al = db.get(Alert, crisis["alert_id"])
            if al and crisis["alert_category"] != "SENSOR_FAULT":
                tkt = create_or_update_ticket_for_alert(db, station=st, alert=al)
                tickets_created += 1
                ticket_info = {"ticket_id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status, "sla_deadline": tkt.sla_deadline.isoformat()}
                ts_m = time.perf_counter()
                notifs = dispatch_multilingual_alerts(
                    db,
                    station=st,
                    alert=al,
                    ticket_id=tkt.id,
                    depth_m=five_pt.latest_valid_depth_m or 0.0,
                    forecasts=fc,
                    faults_filtered=five_pt.sensor_fault_count,
                    citations=crisis["policy_citations"],
                    languages=["en", "mr", "hi"],
                    allow_external_bhashini=False,
                )
                stage_ms[f"multilingual_alert_{st_code}_ms"] = round((time.perf_counter() - ts_m) * 1000.0, 2)

        station_outcomes.append({
            "station_code": st_code,
            "five_point_assessment": summary_dict,
            "hydrology": hydro,
            "forecasts": fc,
            "crisis": crisis,
            "ticket": ticket_info,
            "multilingual_notifications": notifs,
        })

    # Compute P/R/F1 vs hidden truth if provided
    eval_metrics = _compute_detection_metrics(qc_out["qc_results"], truth)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    ev_run = EvaluationRun(
        run_type="replay_studio",
        input_source=scenario_id,
        total_readings=len(raw_rows),
        faults_filtered=qc_out["faults_filtered"],
        depletion_breaches_detected=depletion_breaches,
        forecasts_refreshed=forecasts_refreshed,
        alerts_triggered=alerts_triggered,
        tickets_created=tickets_created,
        total_latency_ms=total_ms,
        within_60s_sla=total_ms < 60000.0,
        stage_timings_ms=stage_ms,
        metrics_json=eval_metrics,
        report_summary=f"Scenario {scenario_id}: {qc_out['faults_filtered']} faults filtered, {depletion_breaches} depletion breaches, {total_ms:.1f}ms total.",
    )
    db.add(ev_run)
    db.flush()

    return {
        "evaluation_run_id": ev_run.id,
        "scenario_id": scenario_id,
        "total_readings": len(raw_rows),
        "faults_filtered": qc_out["faults_filtered"],
        "missing_gaps_detected": qc_out["missing_gaps_detected"],
        "depletion_breaches_detected": depletion_breaches,
        "forecasts_refreshed": forecasts_refreshed,
        "alerts_triggered": alerts_triggered,
        "tickets_created": tickets_created,
        "total_latency_ms": total_ms,
        "within_60s_sla": total_ms < 60000.0,
        "stage_timings_ms": stage_ms,
        "detection_metrics": eval_metrics,
        "station_outcomes": station_outcomes,
    }


def _compute_detection_metrics(qc_results_by_station: Dict[str, Any], truth: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not truth:
        return {"ground_truth_available": False}

    pred_map = {}
    for st_code, qlist in qc_results_by_station.items():
        for q in qlist:
            pred_map[(st_code, q.timestamp_utc.strftime("%Y-%m-%dT%H:%M:%S"))] = q

    tp_f = fp_f = fn_f = tn_f = 0
    tp_d = fp_d = fn_d = 0
    for tr in truth:
        if tr.get("is_missing"):
            continue
        key_ts = tr["timestamp"][:19]
        q = pred_map.get((tr["station_code"], key_ts))
        if q is None:
            continue
        p_fault = q.sensor_fault.fault_type not in ("none", "delayed_telemetry")
        g_fault = bool(tr["is_fault"])
        if p_fault and g_fault:
            tp_f += 1
        elif p_fault and not g_fault:
            fp_f += 1
        elif not p_fault and g_fault:
            fn_f += 1
        else:
            tn_f += 1

        p_dep = bool(q.aquifer_depletion.is_genuine_depletion)
        g_dep = bool(tr["is_depletion"])
        if p_dep and g_dep:
            tp_d += 1
        elif p_dep and not g_dep:
            fp_d += 1
        elif not p_dep and g_dep:
            fn_d += 1

    prec_f = tp_f / max(1, tp_f + fp_f)
    rec_f = tp_f / max(1, tp_f + fn_f)
    f1_f = 2 * prec_f * rec_f / max(1e-9, prec_f + rec_f)

    rec_d = tp_d / max(1, tp_d + fn_d)
    prec_d = tp_d / max(1, tp_d + fp_d)
    f1_d = 2 * prec_d * rec_d / max(1e-9, prec_d + rec_d)

    # False crisis rate: fault readings mistakenly labelled as genuine depletion
    false_crisis_count = sum(
        1 for tr in truth
        if tr.get("is_fault")
        and (pred_map.get((tr["station_code"], tr["timestamp"][:19])) is not None)
        and pred_map[(tr["station_code"], tr["timestamp"][:19])].aquifer_depletion.is_genuine_depletion
    )
    total_fault_gt = sum(1 for tr in truth if tr.get("is_fault"))

    return {
        "ground_truth_available": True,
        "fault_detection": {
            "tp": tp_f, "fp": fp_f, "fn": fn_f,
            "precision": round(prec_f, 3),
            "recall": round(rec_f, 3),
            "f1": round(f1_f, 3),
            "false_crisis_rate": round(false_crisis_count / max(1, total_fault_gt), 3),
        },
        "depletion_detection": {
            "tp": tp_d, "fp": fp_d, "fn": fn_d,
            "precision": round(prec_d, 3),
            "recall": round(rec_d, 3),
            "f1": round(f1_d, 3),
            "missed_depletion_rate": round(fn_d / max(1, tp_d + fn_d), 3),
        },
    }
