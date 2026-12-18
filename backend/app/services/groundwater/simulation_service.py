"""
Synthetic Fault Injection & Groundwater Simulation Lab (Phase 9 of PRD & Integration Spec).
Generates reproducible 6-hourly synthetic streams tagged with is_synthetic=True,
data_origin='synthetic', and simulation_id, then runs the real QC & Depletion pipelines
without contaminating official historical data.
"""
from datetime import datetime, timedelta, timezone
import json
import math
import random
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models.groundwater import (
    DepletionResult,
    GroundwaterReading,
    GWAlert,
    GWStation,
    QCResult,
    Recommendation,
    SimulationRun,
)
from app.services.groundwater.alert_decision_service import AlertDecisionService
from app.services.groundwater.depletion_engine import GroundwaterDepletionEngine
from app.services.groundwater.qc_engine import SensorQCEngine

SIMULATION_SCENARIOS = {
    "normal": "Normal diurnal & seasonal variation (baseline valid stream)",
    "spike": "Scenario A — Isolated sensor spike (must be flagged by QC without raising a depletion alert)",
    "stuck_sensor": "Stuck sensor — repeated identical values across consecutive 6h intervals",
    "drift": "Suspected sensor drift — gradual offset shift with low variance",
    "missing_data": "Missing telemetry — multi-interval communication/power outage gap",
    "noise": "Excessive electronic noise — high-frequency oscillation",
    "genuine_depletion": "Scenario B — Sustained valid groundwater depth increase (triggers depletion candidate)",
    "combined": "Scenario C — Combined depletion trend + isolated spike (QC isolates spike; depletion still detected)",
}


class SimulationService:
    def __init__(self):
        self.qc_engine = SensorQCEngine()
        self.depletion_engine = GroundwaterDepletionEngine()
        self.alert_service = AlertDecisionService()

    def start_simulation(
        self,
        db: Session,
        station: GWStation,
        scenario_type: str,
        seed: int = 42,
        intervals: int = 48,
        severity_multiplier: float = 1.0,
        custom_values: Optional[List[float]] = None,
        replace_previous: bool = False,
    ) -> Dict[str, Any]:
        scenario = scenario_type.strip().lower()
        if scenario not in SIMULATION_SCENARIOS:
            raise ValueError(
                f"Unsupported scenario '{scenario_type}'. Choose from: {', '.join(SIMULATION_SCENARIOS.keys())}"
            )

        if replace_previous:
            prev_sims = list(
                db.execute(select(SimulationRun.id).where(SimulationRun.station_id == station.id)).scalars().all()
            )
            for prev_id in prev_sims:
                self.reset_simulation(db, prev_id)

        sim_id = f"SIM_{uuid.uuid4().hex[:8].upper()}"
        rng = random.Random(seed)

        # Use latest observed depth as documented anchor, fallback 12.0 m BGL
        latest_obs = db.execute(
            select(GroundwaterReading)
            .where(
                GroundwaterReading.station_id == station.id,
                GroundwaterReading.is_synthetic == False,  # noqa: E712
                GroundwaterReading.qc_status == "valid",
                GroundwaterReading.depth_m_bgl.is_not(None),
            )
            .order_by(GroundwaterReading.timestamp.desc())
            .limit(1)
        ).scalar_one_or_none()

        base_depth = float(latest_obs.depth_m_bgl) if latest_obs and latest_obs.depth_m_bgl else 12.0
        start_ts = (latest_obs.timestamp + timedelta(hours=6)) if latest_obs else (datetime.now(timezone.utc) - timedelta(days=12))

        eff_intervals = len(custom_values) if custom_values else intervals

        sim_run = SimulationRun(
            id=sim_id,
            scenario_type=scenario,
            station_id=station.id,
            parameters_json=json.dumps({
                "intervals": eff_intervals,
                "cadence_hours": 6,
                "base_depth_m_bgl": base_depth,
                "severity_multiplier": severity_multiplier,
                "custom_values": custom_values,
            }),
            seed=seed,
            status="running",
        )
        db.add(sim_run)
        db.flush()

        generated_rows: List[GroundwaterReading] = []
        if custom_values:
            for i, val in enumerate(custom_values):
                ts = start_ts + timedelta(hours=6 * i)
                depth = round(float(val), 3) if val is not None else None
                generated_rows.append(
                    GroundwaterReading(
                        station_id=station.id,
                        timestamp=ts,
                        original_timestamp_str=ts.isoformat(),
                        raw_value=depth,
                        processed_value=depth,
                        source_unit="m_bgl",
                        depth_m_bgl=depth,
                        qc_status="valid",
                        data_origin="synthetic",
                        is_synthetic=True,
                        simulation_id=sim_id,
                        original_record_id=f"{sim_id}_{i:03d}",
                    )
                )
        else:
            step_rate = (2.2 * severity_multiplier) / max(1, eff_intervals - 1)
            for i in range(eff_intervals):
                ts = start_ts + timedelta(hours=6 * i)

                # Missing data scenario skips 6 intervals in the middle (or 2 on shorter streams)
                gap_lo = eff_intervals // 3
                gap_hi = min(eff_intervals - 2, gap_lo + max(2, eff_intervals // 8))
                if scenario == "missing_data" and gap_lo <= i <= gap_hi:
                    continue

                diurnal = 0.04 * math.sin(i * math.pi / 2.0) + rng.uniform(-0.03, 0.03)
                depth = base_depth + diurnal

                if scenario == "spike" and i == eff_intervals // 2:
                    depth = base_depth + 16.3 * severity_multiplier
                elif scenario == "stuck_sensor" and gap_lo <= i <= max(gap_lo + 5, gap_hi + 2):
                    depth = round(base_depth + 0.15, 3)
                elif scenario == "drift" and i >= eff_intervals // 2:
                    # Rapid unnaturally flat step drift
                    depth = base_depth + 3.2 * severity_multiplier + rng.uniform(-0.01, 0.01)
                elif scenario == "noise" and gap_lo <= i <= min(eff_intervals - 2, gap_lo + 10):
                    depth = base_depth + (1.45 * severity_multiplier if i % 2 == 0 else -1.35 * severity_multiplier)
                elif scenario == "genuine_depletion":
                    # Sustained deepening across valid intervals
                    depth = base_depth + (step_rate * i) + diurnal * 0.35
                elif scenario == "combined":
                    depth = base_depth + (step_rate * i) + diurnal * 0.35
                    if i == eff_intervals // 2:
                        depth += 15.5 * severity_multiplier

                depth = round(depth, 3)
                generated_rows.append(
                    GroundwaterReading(
                        station_id=station.id,
                        timestamp=ts,
                        original_timestamp_str=ts.isoformat(),
                        raw_value=depth,
                        processed_value=depth,
                        source_unit="m_bgl",
                        depth_m_bgl=depth,
                        qc_status="valid",
                        data_origin="synthetic",
                        is_synthetic=True,
                        simulation_id=sim_id,
                        original_record_id=f"{sim_id}_{i:03d}",
                    )
                )

        db.add_all(generated_rows)
        db.commit()

        # Run real QC and Depletion pipelines strictly scoped to this simulation
        qc_summary = self.qc_engine.run_for_station(db, station, include_synthetic=True, simulation_id=sim_id)
        depletion_summary = self.depletion_engine.evaluate_station(
            db, station, window_days=7, include_synthetic=True, simulation_id=sim_id, persist=True
        )

        # Generate simulation alerts cleanly tagged as synthetic & strictly separated
        created_alerts: List[str] = []
        if qc_summary["suspect_count"] > 0 or qc_summary["invalid_count"] > 0 or len(qc_summary["missing_gaps"]) > 0:
            fault_types = list(qc_summary["fault_breakdown"].keys())
            if qc_summary["missing_gaps"] and "missing" not in fault_types:
                fault_types.append("missing")
            alert = self.alert_service.create_or_dedup_alert(
                db=db,
                station=station,
                alert_type="sensor_fault",
                severity="warning" if qc_summary["suspect_count"] >= 3 else "watch",
                trigger_reason=(
                    f"[SYNTHETIC {sim_id}] QC flagged {qc_summary['suspect_count']} suspect / "
                    f"{qc_summary['invalid_count']} invalid reading(s) ({', '.join(fault_types) or 'gap'})."
                ),
                evidence={
                    "simulation_id": sim_id,
                    "scenario": scenario,
                    "fault_types": fault_types,
                    "qc_summary": qc_summary,
                },
                risk_score=45.0,
                is_synthetic=True,
                dedup_suffix=sim_id,
            )
            created_alerts.append(alert.id)

        if depletion_summary["depletion_status"] in ("watch", "warning", "critical"):
            alert = self.alert_service.create_or_dedup_alert(
                db=db,
                station=station,
                alert_type="depletion",
                severity=depletion_summary["depletion_status"],
                trigger_reason=(
                    f"[SYNTHETIC {sim_id}] Sustained valid depth increase detected "
                    f"(risk score {depletion_summary['risk_score']}/100, trend: {depletion_summary['trend']})."
                ),
                evidence={
                    "simulation_id": sim_id,
                    "scenario": scenario,
                    "score_breakdown": depletion_summary.get("score_breakdown", {}),
                    "evidence": depletion_summary.get("evidence", []),
                },
                risk_score=depletion_summary["risk_score"],
                is_synthetic=True,
                dedup_suffix=sim_id,
            )
            created_alerts.append(alert.id)

        sim_run.status = "completed"
        sim_run.ended_at = datetime.now(timezone.utc)
        db.commit()

        return self.get_simulation_status(db, sim_id, qc_summary=qc_summary, depletion_summary=depletion_summary, alert_ids=created_alerts)

    def get_simulation_status(
        self,
        db: Session,
        sim_id: str,
        qc_summary: Dict[str, Any] | None = None,
        depletion_summary: Dict[str, Any] | None = None,
        alert_ids: List[str] | None = None,
    ) -> Dict[str, Any]:
        sim_run = db.execute(select(SimulationRun).where(SimulationRun.id == sim_id)).scalar_one_or_none()
        if not sim_run:
            raise LookupError(f"Simulation '{sim_id}' not found.")

        station = db.execute(select(GWStation).where(GWStation.id == sim_run.station_id)).scalar_one_or_none()
        readings = list(
            db.execute(
                select(GroundwaterReading)
                .where(GroundwaterReading.simulation_id == sim_id)
                .order_by(GroundwaterReading.timestamp.asc())
            ).scalars().all()
        )
        reading_ids = [r.id for r in readings]
        qc_rows_by_rid: Dict[str, QCResult] = {}
        if reading_ids:
            qc_rows = db.execute(select(QCResult).where(QCResult.reading_id.in_(reading_ids))).scalars().all()
            qc_rows_by_rid = {q.reading_id: q for q in qc_rows}

        if qc_summary is None:
            fault_breakdown: Dict[str, int] = {}
            valid_cnt = sum(1 for r in readings if r.qc_status == "valid")
            suspect_cnt = sum(1 for r in readings if r.qc_status in ("suspect", "missing"))
            invalid_cnt = sum(1 for r in readings if r.qc_status == "invalid")
            for r in readings:
                if r.qc_status != "valid" and r.fault_type:
                    fault_breakdown[r.fault_type] = fault_breakdown.get(r.fault_type, 0) + 1
            qc_summary = {
                "station_id": sim_run.station_id,
                "station_code": station.station_code if station else None,
                "total_evaluated": len(readings),
                "valid_count": valid_cnt,
                "suspect_count": suspect_cnt,
                "invalid_count": invalid_cnt,
                "missing_gaps": [],
                "fault_breakdown": fault_breakdown,
            }

        if depletion_summary is None and station is not None:
            depletion_summary = self.depletion_engine.evaluate_station(
                db, station, window_days=7, include_synthetic=True, simulation_id=sim_id, persist=False
            )

        db_alerts = list(
            db.execute(
                select(GWAlert).where(GWAlert.is_synthetic == True, GWAlert.dedup_key.contains(sim_id))  # noqa: E712
            ).scalars().all()
        )
        resolved_alert_ids = alert_ids if alert_ids is not None else [a.id for a in db_alerts]

        serialized_alerts: List[Dict[str, Any]] = []
        for al in db_alerts:
            recs = list(db.execute(select(Recommendation).where(Recommendation.alert_id == al.id)).scalars().all())
            primary_action = recs[0].action_text if recs else al.trigger_reason
            serialized_alerts.append({
                "id": al.id,
                "station_id": al.station_id,
                "alert_type": al.alert_type,
                "severity": al.severity,
                "status": al.status,
                "risk_score": al.risk_score,
                "trigger_reason": al.trigger_reason,
                "evidence": json.loads(al.evidence_json) if al.evidence_json else {},
                "is_synthetic": al.is_synthetic,
                "recommendations": [
                    {
                        "id": rec.id,
                        "action_text": rec.action_text,
                        "rationale": rec.rationale,
                        "priority": rec.priority,
                        "status": rec.status,
                    }
                    for rec in recs
                ],
                "multilingual_advisory": self.alert_service.build_multilingual_advisory(
                    station=station,
                    alert_type=al.alert_type,
                    severity=al.severity,
                    risk_score=al.risk_score,
                    action_text=primary_action,
                ),
            })

        return {
            "simulation_id": sim_run.id,
            "scenario_type": sim_run.scenario_type,
            "scenario_description": SIMULATION_SCENARIOS.get(sim_run.scenario_type, sim_run.scenario_type),
            "station_id": sim_run.station_id,
            "station_code": station.station_code if station else None,
            "station_name": station.name if station else None,
            "seed": sim_run.seed,
            "status": sim_run.status,
            "is_synthetic": True,
            "data_origin": "synthetic",
            "reading_count": len(readings),
            "qc_summary": qc_summary,
            "depletion_summary": depletion_summary,
            "alert_ids": resolved_alert_ids,
            "alerts": serialized_alerts,
            "readings": [
                {
                    "id": r.id,
                    "station_id": r.station_id,
                    "timestamp": r.timestamp.isoformat(),
                    "raw_value": r.raw_value,
                    "processed_value": r.processed_value,
                    "qc_status": r.qc_status,
                    "fault_type": r.fault_type,
                    "detection_method": qc_rows_by_rid[r.id].method if r.id in qc_rows_by_rid else None,
                    "reason": qc_rows_by_rid[r.id].reason if r.id in qc_rows_by_rid else None,
                    "data_origin": r.data_origin,
                    "is_synthetic": r.is_synthetic,
                    "simulation_id": r.simulation_id,
                }
                for r in readings
            ],
        }

    def reset_simulation(self, db: Session, sim_id: str) -> Dict[str, Any]:
        sim_run = db.execute(select(SimulationRun).where(SimulationRun.id == sim_id)).scalar_one_or_none()
        if not sim_run:
            raise LookupError(f"Simulation '{sim_id}' not found.")

        reading_ids = list(
            db.execute(select(GroundwaterReading.id).where(GroundwaterReading.simulation_id == sim_id)).scalars().all()
        )
        if reading_ids:
            db.execute(delete(QCResult).where(QCResult.reading_id.in_(reading_ids)))

        alert_ids = list(
            db.execute(
                select(GWAlert.id).where(GWAlert.is_synthetic == True, GWAlert.dedup_key.contains(sim_id))  # noqa: E712
            ).scalars().all()
        )
        if alert_ids:
            db.execute(delete(Recommendation).where(Recommendation.alert_id.in_(alert_ids)))
            db.execute(delete(GWAlert).where(GWAlert.id.in_(alert_ids)))

        del_reads = db.execute(
            delete(GroundwaterReading).where(GroundwaterReading.simulation_id == sim_id)
        ).rowcount or 0
        db.execute(
            delete(DepletionResult).where(DepletionResult.station_id == sim_run.station_id, DepletionResult.is_synthetic == True)  # noqa: E712
        )
        db.delete(sim_run)
        db.commit()
        return {"success": True, "simulation_id": sim_id, "deleted_readings": del_reads}
