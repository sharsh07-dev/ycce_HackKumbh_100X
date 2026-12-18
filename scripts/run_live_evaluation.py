"""One-command 60-second live evaluation runner + QC ablation + forecast evaluation report generator.

Usage:
    python scripts/run_live_evaluation.py --input data/evaluation/unseen_dwlr.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from sqlalchemy import select

from app.db.base import Base
from app.db.seed import seed_core_entities
from app.db.session import get_engine, session_scope
from app.models.domain import Alert, EvaluationRun, Station
from app.schemas.telemetry import StationFivePointAssessment
from app.services.alerts.multilingual import dispatch_multilingual_alerts
from app.services.decision_support.crisis_engine import evaluate_crisis_and_generate_alert
from app.services.evaluation.replay_engine import (
    SCENARIO_DEFINITIONS,
    generate_unseen_scenario_payload,
    run_replay_evaluation,
)
from app.services.forecasting.forecaster import load_model_bundle, refresh_station_forecasts
from app.services.governance.workflow import create_or_update_ticket_for_alert
from app.services.hydrology.analytics import compute_station_hydrology
from app.services.ingestion.pipeline import ingest_and_qc_batch, parse_csv_rows
from app.services.policy_rag.rag_engine import PolicyRAGEngine


def run_qc_ablation_suite(tmp_dir: Path) -> List[Dict[str, Any]]:
    """Run raw-uncleaned vs QC-validated pipeline ablation in an isolated temp DB across all 7 scenarios."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.base import Base
    from app.db.seed import seed_core_entities

    ablation_db_path = tmp_dir / "qc_ablation_eval.db"
    if ablation_db_path.exists():
        ablation_db_path.unlink()
    abl_engine = create_engine(f"sqlite:///{ablation_db_path.as_posix()}", future=True)
    Base.metadata.create_all(bind=abl_engine)
    AblSession = sessionmaker(bind=abl_engine, autoflush=False, autocommit=False)

    ablation_rows: List[Dict[str, Any]] = []
    with AblSession() as db:
        seed_core_entities(db)
        PolicyRAGEngine().index_policy_corpus(db)
        for sc in SCENARIO_DEFINITIONS:
            sc_id = sc["id"]
            st_code = f"ABL-{sc_id[:8].upper()}"
            rows, truth = generate_unseen_scenario_payload(sc_id, station_code=st_code, seed=2026)

            warn_th = float(rows[0]["metadata"]["warning_threshold_m"])
            raw_false_crises = sum(
                1 for r, t in zip(rows, truth)
                if t["is_fault"] and abs(float(r["water_level_depth_m"])) >= warn_th
            )

            res = run_replay_evaluation(db, scenario_id=sc_id, custom_rows=rows, ground_truth=truth)
            db.commit()
            m = res["detection_metrics"]
            f_met = m.get("fault_detection", {})
            d_met = m.get("depletion_detection", {})

            ablation_rows.append({
                "scenario_id": sc_id,
                "readings": len(rows),
                "raw_uncleaned_false_crises": raw_false_crises,
                "qc_filtered_faults": res["faults_filtered"],
                "qc_missing_gaps": res["missing_gaps_detected"],
                "qc_false_crisis_rate": f_met.get("false_crisis_rate", 0.0),
                "fault_precision": f_met.get("precision", 0.0),
                "fault_recall": f_met.get("recall", 0.0),
                "fault_f1": f_met.get("f1", 0.0),
                "depletion_recall": d_met.get("recall", 0.0),
                "depletion_f1": d_met.get("f1", 0.0),
                "missed_depletion_rate": d_met.get("missed_depletion_rate", 0.0),
                "latency_ms": res["total_latency_ms"],
            })
    abl_engine.dispose()
    return ablation_rows


def run_live_stage_evaluation(
    input_csv: Path,
    truth_json: Path | None = None,
    output_dir: Path | None = None,
    docs_output_dir: Path | None = None,
) -> Dict[str, Any]:
    t_total_start = time.perf_counter()
    stage_timings: Dict[str, float] = {}

    t0 = time.perf_counter()
    Base.metadata.create_all(bind=get_engine())
    load_model_bundle()  # preload into RAM before live timer or measure warm-up
    stage_timings["startup_model_preload_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

    if not input_csv.exists():
        from scripts.inject_faults import create_unseen_stage_dataset
        create_unseen_stage_dataset(input_csv, truth_json or input_csv.with_name("unseen_dwlr_truth.json"))

    t_read = time.perf_counter()
    raw_rows = parse_csv_rows(input_csv.read_text(encoding="utf-8"))
    # Reconstruct metadata dict from flat CSV columns if present
    for r in raw_rows:
        meta = {}
        for k in ("unit", "timezone", "latitude", "longitude", "aquifer_type", "specific_yield", "well_depth_m", "watch_threshold_m", "warning_threshold_m", "critical_threshold_m", "emergency_threshold_m"):
            if k in r and str(r[k]).strip() != "":
                meta[k] = r[k]
        r["metadata"] = meta
    stage_timings["csv_load_ms"] = round((time.perf_counter() - t_read) * 1000.0, 2)

    with session_scope() as db:
        seed_core_entities(db)
        rag = PolicyRAGEngine()
        t_rag_idx = time.perf_counter()
        rag.index_policy_corpus(db)
        stage_timings["policy_index_ms"] = round((time.perf_counter() - t_rag_idx) * 1000.0, 2)

        # If re-running live evaluation over the exact same unseen CSV, clear prior live_stage_unseen raw/validated rows for those stations so evaluation runs freshly
        from app.models.domain import Notification, OfficerTicket, RawReading, ValidatedReading, QCEvent
        target_codes = {str(r.get("station_id") or r.get("station_code") or "").strip() for r in raw_rows}
        prior_live_st_ids = [
            s.id for s in db.execute(select(Station).where(Station.station_code.in_(target_codes))).scalars().all()
        ]
        if prior_live_st_ids:
            prior_live_raw = db.execute(
                select(RawReading).where(
                    RawReading.station_id.in_(prior_live_st_ids),
                    RawReading.source.in_(["live_stage_unseen", "unseen_judge_stream"]),
                )
            ).scalars().all()
            if prior_live_raw:
                live_ts = [r.timestamp for r in prior_live_raw]
                for r in prior_live_raw:
                    db.delete(r)
                for vr in db.execute(select(ValidatedReading).where(ValidatedReading.station_id.in_(prior_live_st_ids), ValidatedReading.timestamp.in_(live_ts))).scalars().all():
                    db.delete(vr)
                for qe in db.execute(select(QCEvent).where(QCEvent.station_id.in_(prior_live_st_ids), QCEvent.timestamp.in_(live_ts))).scalars().all():
                    db.delete(qe)
                for n in db.execute(select(Notification).where(Notification.station_id.in_(prior_live_st_ids))).scalars().all():
                    db.delete(n)
                for t in db.execute(select(OfficerTicket).where(OfficerTicket.station_id.in_(prior_live_st_ids))).scalars().all():
                    db.delete(t)
                for a in db.execute(select(Alert).where(Alert.station_id.in_(prior_live_st_ids))).scalars().all():
                    db.delete(a)
                db.flush()

        # 1-4: Normalize, validate, 4-layer causal QC, separate fault vs depletion
        t_qc = time.perf_counter()
        qc_out = ingest_and_qc_batch(db, raw_rows, source="live_stage_unseen", eval_now=datetime(2026, 12, 19, tzinfo=timezone.utc))
        stage_timings["normalize_and_qc_ms"] = round((time.perf_counter() - t_qc) * 1000.0, 2)

        live_station_results = []
        alerts_triggered = 0
        tickets_created = 0
        forecasts_refreshed = 0
        breaches_detected = 0

        for st_code, summary_dict in qc_out["station_summaries"].items():
            st = db.execute(select(Station).where(Station.station_code == st_code)).scalar_one()

            t_h = time.perf_counter()
            hydro = compute_station_hydrology(db, st, persist=True)
            stage_timings[f"hydrology_{st_code}_ms"] = round((time.perf_counter() - t_h) * 1000.0, 2)

            t_f = time.perf_counter()
            fc = refresh_station_forecasts(db, st, persist=True)
            forecasts_refreshed += 3
            stage_timings[f"forecast_7d_1m_6m_{st_code}_ms"] = round((time.perf_counter() - t_f) * 1000.0, 2)

            five_pt = StationFivePointAssessment(**summary_dict)
            t_c = time.perf_counter()
            crisis = evaluate_crisis_and_generate_alert(db, st, five_pt, hydro, fc, rag_engine=rag)
            stage_timings[f"crisis_rag_decision_{st_code}_ms"] = round((time.perf_counter() - t_c) * 1000.0, 2)

            if five_pt.genuine_depletion_flagged or crisis["risk_level"] in {"WARNING", "CRITICAL", "EMERGENCY"}:
                breaches_detected += 1

            ticket_payload = None
            notifs_payload = []
            if crisis["alert_id"]:
                alerts_triggered += 1
                al = db.get(Alert, crisis["alert_id"])
                if al and crisis["alert_category"] != "SENSOR_FAULT":
                    t_t = time.perf_counter()
                    tkt = create_or_update_ticket_for_alert(db, station=st, alert=al)
                    tickets_created += 1
                    ticket_payload = {"ticket_code": tkt.ticket_code, "status": tkt.status, "sla_deadline": tkt.sla_deadline.isoformat()}
                    notifs_payload = dispatch_multilingual_alerts(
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
                    stage_timings[f"ticket_and_multilingual_{st_code}_ms"] = round((time.perf_counter() - t_t) * 1000.0, 2)

            live_station_results.append({
                "station_code": st_code,
                "five_point_assessment": summary_dict,
                "hydrology": hydro,
                "forecasts": fc,
                "crisis": crisis,
                "ticket": ticket_payload,
                "multilingual_alerts": notifs_payload,
            })

        live_total_ms = round((time.perf_counter() - t_total_start) * 1000.0, 2)
        db.add(
            EvaluationRun(
                run_type="live_60s",
                input_source=str(input_csv),
                total_readings=len(raw_rows),
                faults_filtered=qc_out["faults_filtered"],
                depletion_breaches_detected=breaches_detected,
                forecasts_refreshed=forecasts_refreshed,
                alerts_triggered=alerts_triggered,
                tickets_created=tickets_created,
                total_latency_ms=live_total_ms,
                within_60s_sla=live_total_ms < 60000.0,
                stage_timings_ms=stage_timings,
                report_summary=f"Live stage pass={live_total_ms < 60000.0} in {live_total_ms:.1f}ms",
            )
        )

    # Also run full QC ablation benchmark in isolated DB (separate from live stage timing!)
    eval_dir = output_dir or (PROJECT_ROOT / "data" / "evaluation")
    eval_dir.mkdir(parents=True, exist_ok=True)
    ablation_rows = run_qc_ablation_suite(eval_dir)
    docs_dir = docs_output_dir or (PROJECT_ROOT / "docs")
    docs_dir.mkdir(parents=True, exist_ok=True)

    fc_metrics_src = PROJECT_ROOT / "data" / "processed" / "forecast_metrics.csv"
    fc_metrics_dst = eval_dir / "forecast_metrics.csv"
    if fc_metrics_src.exists():
        fc_metrics_dst.write_text(fc_metrics_src.read_text(encoding="utf-8"), encoding="utf-8")

    ablation_df = pd.DataFrame(ablation_rows)
    ablation_df.to_csv(eval_dir / "qc_ablation_report.csv", index=False)

    latency_report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "input_file": str(input_csv),
        "total_live_latency_ms": live_total_ms,
        "total_live_latency_sec": round(live_total_ms / 1000.0, 3),
        "within_60s_sla": live_total_ms < 60000.0,
        "stage_timings_ms": stage_timings,
    }
    (eval_dir / "latency_report.json").write_text(json.dumps(latency_report, indent=2), encoding="utf-8")

    eval_payload = {
        "latency": latency_report,
        "live_stage": {
            "total_readings": len(raw_rows),
            "faults_filtered": qc_out["faults_filtered"],
            "depletion_breaches_detected": breaches_detected,
            "forecasts_refreshed": forecasts_refreshed,
            "alerts_triggered": alerts_triggered,
            "tickets_created": tickets_created,
            "stations": live_station_results,
        },
        "qc_ablation": ablation_rows,
    }
    (eval_dir / "evaluation_results.json").write_text(json.dumps(eval_payload, indent=2, default=str), encoding="utf-8")

    # Generate markdown EVAL_REPORT.md
    _write_eval_markdown(docs_dir / "EVAL_REPORT.md", eval_payload, fc_metrics_src)
    print(f"Live 60s Stage Completed in {live_total_ms:.1f} ms ({live_total_ms/1000.0:.3f} s) | SLA <60s: {live_total_ms < 60000.0}")
    print(f"Faults filtered={qc_out['faults_filtered']} | Depletion breaches={breaches_detected} | Forecasts={forecasts_refreshed} | Alerts={alerts_triggered} | Tickets={tickets_created}")
    return eval_payload


def _write_eval_markdown(path: Path, payload: Dict[str, Any], fc_metrics_path: Path) -> None:
    lat = payload["latency"]
    live = payload["live_stage"]
    ablation = payload["qc_ablation"]

    lines = [
        "# AquaSentinel AI — Scientific Validation & 60-Second Live Evaluation Report",
        "",
        f"**Evaluation Timestamp:** {lat['evaluated_at']}  ",
        f"**Unseen Input Stream:** `{lat['input_file']}`  ",
        f"**End-to-End Live Stage Latency:** **{lat['total_live_latency_ms']:.2f} ms ({lat['total_live_latency_sec']} s)** — **60-Second SLA Passed: {lat['within_60s_sla']}**",
        "",
        "---",
        "",
        "## 1. Live 60-Second Stage Outcomes",
        f"- **Readings Processed:** {live['total_readings']}",
        f"- **Sensor Faults Quarantined:** {live['faults_filtered']}",
        f"- **Genuine Depletion Breaches Detected:** {live['depletion_breaches_detected']}",
        f"- **Forecast Horizons Refreshed (7d, 1m, 6m):** {live['forecasts_refreshed']}",
        f"- **Grounded Crisis Alerts Triggered:** {live['alerts_triggered']}",
        f"- **Geo-Tagged Field Officer Tickets Logged:** {live['tickets_created']}",
        "",
        "### Stage Latency Breakdown",
        "| Stage | Duration (ms) |",
        "|---|---|",
    ]
    for k, v in lat["stage_timings_ms"].items():
        lines.append(f"| `{k}` | {v} |")

    lines.extend([
        "",
        "---",
        "",
        "## 2. QC Ablation Study: Raw-Uncleaned vs QC-Validated Pipeline",
        "| Scenario | Readings | Raw Uncleaned False Crises | QC Faults Filtered | False Crisis Rate | Fault Precision | Fault Recall | Fault F1 | Depletion Recall | Latency (ms) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ])
    for r in ablation:
        lines.append(
            f"| `{r['scenario_id']}` | {r['readings']} | {r['raw_uncleaned_false_crises']} | {r['qc_filtered_faults']} | {r['qc_false_crisis_rate']} | {r['fault_precision']} | {r['fault_recall']} | {r['fault_f1']} | {r['depletion_recall']} | {r['latency_ms']} |"
        )

    if fc_metrics_path.exists():
        fc_df = pd.read_csv(fc_metrics_path)
        lines.extend([
            "",
            "---",
            "",
            "## 3. Multi-Horizon Forecasting Chronological Holdout Evaluation (Zero Future Leakage)",
            "| Horizon | Model Family | Champion | MAE (m) | RMSE (m) | R² | PI90 Coverage (%) | Persistence Imp. (%) |",
            "|---|---|---|---|---|---|---|---|",
        ])
        for _, row in fc_df.iterrows():
            lines.append(
                f"| {row['horizon']} | `{row['model_family']}` | {'YES' if row['is_champion'] else ''} | {row['mae_m']} | {row['rmse_m']} | {row['r2']} | {row['pi90_coverage_pct']} | {row['persistence_improvement_pct']} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Provenance & Methodology Caveats",
        "- Forecast models are trained on the clearly labelled 10-year calibrated Nagpur/Vidarbha benchmark (`data/processed/nagpur_10yr_daily.csv`) with strict chronological target cutoffs and training-only fitted scalers/climatology.",
        "- Policy RAG citations are retrieved from the downloaded 198-page CGWB *Manual on Artificial Recharge of Ground Water* PDF and verified Maharashtra Groundwater Act 2009 / Atal Bhujal Yojana / CGWB 2023 Nagpur block records.",
        "- No external LLM or external Bhashini API call is required on the mandatory 60-second live path.",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run AquaSentinel AI 60-second live evaluation.")
    parser.add_argument("--input", type=str, default=str(PROJECT_ROOT / "data" / "evaluation" / "unseen_dwlr.csv"))
    args = parser.parse_args()
    run_live_stage_evaluation(Path(args.input))
