"""Deterministic, explainable Crisis Decision Support & Risk Engine with alert deduplication."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import Alert, AlertEvidence, RiskAssessment, Station
from app.schemas.telemetry import StationFivePointAssessment
from app.services.policy_rag.rag_engine import PolicyRAGEngine


def evaluate_crisis_and_generate_alert(
    db: Session,
    station: Station,
    five_pt: StationFivePointAssessment,
    hydrology: Dict[str, Any],
    forecasts: Dict[str, Any],
    *,
    rag_engine: Optional[PolicyRAGEngine] = None,
) -> Dict[str, Any]:
    """Synthesize QC, hydrology, multi-horizon forecasts, and policy RAG into RiskAssessment + deduplicated Alert."""
    rag = rag_engine or PolicyRAGEngine()
    now_utc = datetime.now(timezone.utc)

    latest_depth = five_pt.latest_valid_depth_m
    stage_pct = hydrology.get("extraction", {}).get("stage_of_extraction_pct")
    horizons = forecasts.get("horizons", {})
    pred_7d = horizons.get("7d", {}).get("predicted_end_depth_m")
    pred_1m = horizons.get("1m", {}).get("predicted_end_depth_m")
    pred_6m = horizons.get("6m", {}).get("predicted_end_depth_m")

    triggered_thresholds: List[str] = []
    if latest_depth is not None:
        if latest_depth >= station.emergency_threshold_m:
            triggered_thresholds.append(f"Current valid depth {latest_depth:.2f}m >= Emergency threshold {station.emergency_threshold_m:.1f}m")
        elif latest_depth >= station.critical_threshold_m:
            triggered_thresholds.append(f"Current valid depth {latest_depth:.2f}m >= Critical threshold {station.critical_threshold_m:.1f}m")
        elif latest_depth >= station.warning_threshold_m:
            triggered_thresholds.append(f"Current valid depth {latest_depth:.2f}m >= Warning threshold {station.warning_threshold_m:.1f}m")
        elif latest_depth >= station.watch_threshold_m:
            triggered_thresholds.append(f"Current valid depth {latest_depth:.2f}m >= Watch threshold {station.watch_threshold_m:.1f}m")

    if pred_7d is not None and pred_7d >= station.critical_threshold_m:
        triggered_thresholds.append(f"7-day forecast {pred_7d:.2f}m crosses Critical threshold {station.critical_threshold_m:.1f}m")
    if pred_1m is not None and pred_1m >= station.critical_threshold_m:
        triggered_thresholds.append(f"1-month forecast {pred_1m:.2f}m crosses Critical threshold {station.critical_threshold_m:.1f}m")
    if stage_pct is not None and stage_pct >= 90.0:
        triggered_thresholds.append(f"CGWB/proxy extraction stage {stage_pct:.1f}% >= 90% Critical threshold")
    if five_pt.genuine_depletion_flagged:
        triggered_thresholds.append("Sustained multi-step genuine groundwater depletion trajectory detected")

    # Compute deterministic risk level combining current state & horizon trajectory
    risk_level = five_pt.depletion_risk
    if risk_level in {"NORMAL", "WATCH"} and pred_7d is not None and pred_7d >= station.critical_threshold_m and five_pt.genuine_depletion_flagged:
        risk_level = "WARNING"

    # Composite risk score 0..100
    depth_ratio = min(1.0, (latest_depth or 0.0) / max(1.0, station.emergency_threshold_m))
    stage_ratio = min(1.0, (stage_pct or 60.0) / 110.0)
    slope_7d = hydrology.get("trends", {}).get("weekly_slope_m_per_day")
    slope_val = max(0.0, slope_7d if slope_7d is not None else 0.0)
    slope_ratio = min(1.0, slope_val / 0.4)
    cgwb_category = hydrology.get("extraction", {}).get("extraction_category", "UNKNOWN")
    rain_corr = hydrology.get("recharge", {}).get("rainfall_correlation_r")
    rain_lag = hydrology.get("recharge", {}).get("rainfall_lag_days")
    daily_rech_idx = hydrology.get("recharge", {}).get("daily_recharge_index")
    seasonal_rech_idx = hydrology.get("recharge", {}).get("seasonal_recharge_index")
    rapid_depletion = bool(hydrology.get("aquifer_risk", {}).get("rapid_depletion_trend", False))
    risk_score = round((0.45 * depth_ratio + 0.30 * slope_ratio + 0.25 * stage_ratio) * 100.0, 1)

    depl_prob = round(min(0.99, max(0.05, 0.25 + (0.45 if five_pt.genuine_depletion_flagged else 0.0) + 0.30 * slope_ratio)), 3)

    uncertainty_notes = (
        f"Data confidence: {five_pt.data_confidence}. "
        f"Sensor faults quarantined: {five_pt.sensor_fault_count}. "
        "Forecasts use climatological rainfall/ET assumptions (zero future weather leakage)."
    )

    risk_row = RiskAssessment(
        station_id=station.id,
        assessed_at=now_utc,
        sensor_health_status=five_pt.sensor_health,
        groundwater_trend=five_pt.groundwater_trend,
        depletion_risk_level=risk_level,
        data_confidence=five_pt.data_confidence,
        crisis_status=five_pt.crisis_status,
        risk_score=risk_score,
        depletion_probability=depl_prob,
        triggered_thresholds=triggered_thresholds,
        evidence_json={
            "latest_valid_depth_m": latest_depth,
            "forecast_7d_m": pred_7d,
            "forecast_1m_m": pred_1m,
            "forecast_6m_m": pred_6m,
            "stage_of_extraction_pct": stage_pct,
            "cgwb_category": cgwb_category,
            "water_table_slope_7d_m_per_day": slope_7d,
            "rainfall_correlation_r": rain_corr,
            "rainfall_lag_days": rain_lag,
            "daily_recharge_index": daily_rech_idx,
            "seasonal_recharge_index": seasonal_rech_idx,
            "rapid_depletion_trend": rapid_depletion,
            "sensor_fault_count": five_pt.sensor_fault_count,
        },
        uncertainty_notes=uncertainty_notes,
    )
    db.add(risk_row)
    db.flush()

    # Determine if an Alert should be created/updated:
    # Case A: Genuine aquifer crisis (WARNING / CRITICAL / EMERGENCY)
    # Case B: Pure sensor fault with zero genuine depletion -> Sensor Maintenance Alert (never mislabelled as aquifer drop!)
    alert_obj: Optional[Alert] = None
    citations: List[Dict[str, Any]] = []

    if risk_level in {"WARNING", "CRITICAL", "EMERGENCY"} or five_pt.genuine_depletion_flagged:
        alert_cat = "COMBINED" if five_pt.sensor_fault_count > 0 else "AQUIFER_CRISIS"
        query_str = (
            f"{station.district} {station.taluka} {station.aquifer_type} groundwater depletion "
            f"{risk_level} extraction reduction artificial recharge percolation tank check dam micro-irrigation"
        )
        citations = rag.retrieve_grounded_evidence(
            db,
            query_text=query_str,
            risk_level=risk_level,
            aquifer_type=station.aquifer_type,
            top_k=3,
        )
        intervention_txt = _compose_grounded_intervention(station, risk_level, citations, hydrology)
        slope_note = f"{slope_7d:+.4f} m/d" if slope_7d is not None else "N/A"
        stage_label = f"{stage_pct:.1f}% ({cgwb_category})" if stage_pct is not None else f"INSUFFICIENT_DATA ({cgwb_category})"
        rain_note = f"r={rain_corr:.3f} (lag {rain_lag}d)" if rain_corr is not None else "r=N/A"
        summary_en = (
            f"[{risk_level}] Genuine groundwater depletion verified at {station.name} ({station.station_code}, "
            f"{station.taluka}, {station.district}, {station.aquifer_type}). Valid depth={latest_depth:.2f} m_bgl, "
            f"7d slope={slope_note}, CGWB stage={stage_label}, rain corr={rain_note} "
            f"(7d={pred_7d}m, 1m={pred_1m}m, 6m={pred_6m}m). {five_pt.sensor_fault_count} sensor fault(s) isolated prior to modeling."
        )
        resp_role = "District Collector / Policymaker & Water Manager" if risk_level in {"CRITICAL", "EMERGENCY"} else "Water Manager & Field Officer"
        timeline = "Immediate (< 24 hours)" if risk_level in {"CRITICAL", "EMERGENCY"} else "48-72 hours"

        dedup_key = f"{station.station_code}:{alert_cat}"
        existing = db.execute(
            select(Alert).where(Alert.dedup_key == dedup_key, Alert.status.in_(["OPEN", "ACKNOWLEDGED", "APPROVED", "ESCALATED"]))
        ).scalar_one_or_none()

        if existing is None:
            alert_obj = Alert(
                station_id=station.id,
                dedup_key=dedup_key,
                alert_category=alert_cat,
                risk_level=risk_level,
                status="OPEN",
                title=f"[{risk_level}] Genuine Depletion Breach at {station.station_code} ({station.taluka})",
                summary_en=summary_en,
                recommended_intervention=intervention_txt,
                responsible_role=resp_role,
                expected_timeline=timeline,
                uncertainty_note=uncertainty_notes,
            )
            db.add(alert_obj)
            db.flush()
            for cit in citations:
                db.add(AlertEvidence(alert_id=alert_obj.id, **cit))
        else:
            existing.risk_level = risk_level
            existing.summary_en = summary_en
            existing.recommended_intervention = intervention_txt
            existing.updated_at = now_utc
            alert_obj = existing
        db.flush()

    elif five_pt.sensor_fault_count > 0:
        # Pure sensor fault -> isolated maintenance alert, NEVER aquifer depletion crisis
        dedup_key = f"{station.station_code}:SENSOR_FAULT"
        existing = db.execute(
            select(Alert).where(Alert.dedup_key == dedup_key, Alert.status.in_(["OPEN", "ACKNOWLEDGED"]))
        ).scalar_one_or_none()
        summary_en = (
            f"[SENSOR QC] Isolated {five_pt.sensor_fault_count} sensor fault(s) at {station.station_code} "
            f"({', '.join(five_pt.evidence.get('fault_types', []))}). Aquifer depth remains normal at {latest_depth} m_bgl; no aquifer crisis triggered."
        )
        if existing is None:
            alert_obj = Alert(
                station_id=station.id,
                dedup_key=dedup_key,
                alert_category="SENSOR_FAULT",
                risk_level="WATCH",
                status="OPEN",
                title=f"[SENSOR QC] Faulty DWLR Reading Quarantined at {station.station_code}",
                summary_en=summary_en,
                recommended_intervention="Inspect pressure transducer calibration, battery voltage, and modem telemetry health; do not impose pumping restrictions based on quarantined fault.",
                responsible_role="Telemetry Field Technician / Water Manager",
                expected_timeline="48 hours",
                uncertainty_note=uncertainty_notes,
            )
            db.add(alert_obj)
            db.flush()
        else:
            existing.summary_en = summary_en
            existing.updated_at = now_utc
            alert_obj = existing
        db.flush()

    return {
        "risk_assessment_id": risk_row.id,
        "station_code": station.station_code,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "depletion_probability": depl_prob,
        "triggered_thresholds": triggered_thresholds,
        "uncertainty_notes": uncertainty_notes,
        "alert_id": alert_obj.id if alert_obj else None,
        "alert_category": alert_obj.alert_category if alert_obj else None,
        "alert_title": alert_obj.title if alert_obj else None,
        "recommended_intervention": alert_obj.recommended_intervention if alert_obj else None,
        "policy_citations": citations,
    }


def _compose_grounded_intervention(
    station: Station,
    risk_level: str,
    citations: List[Dict[str, Any]],
    hydrology: Dict[str, Any],
) -> str:
    is_basalt = "basalt" in station.aquifer_type.lower()
    stage = hydrology.get("extraction", {}).get("stage_of_extraction_pct")
    cgwb_cat = hydrology.get("extraction", {}).get("extraction_category", "UNKNOWN")
    slope_7d = hydrology.get("trends", {}).get("weekly_slope_m_per_day")
    rain_corr = hydrology.get("recharge", {}).get("rainfall_correlation_r")
    stage_note = f" (CGWB Stage of Extraction {stage:.1f}% · {cgwb_cat})" if stage is not None else f" (CGWB Category: {cgwb_cat})"
    slope_note = f" | 7d slope {slope_7d:+.4f} m/d" if slope_7d is not None else ""
    corr_note = f" | Rain r={rain_corr:.3f}" if rain_corr is not None else ""
    cit_refs = "; ".join(f"{c['document_title']} ({c['section']}, p.{c['page_number']})" for c in citations)

    if risk_level in {"CRITICAL", "EMERGENCY"}:
        core = (
            f"1) Enforce Section 4 pumping/borewell regulation under Maharashtra Groundwater Act 2009{stage_note}{slope_note}{corr_note} and convene Watershed Water Resources Committee (Section 29). "
            f"2) Mandate immediate 20-30% extraction curtailment via PMKSY micro-irrigation & Atal Jal community water budgeting. "
            f"3) Prioritize {'distributed percolation tanks, nalah bunds, and dug-well gravity recharge (CGWB Table 5.3 Group-I Basalt)' if is_basalt else 'recharge basins, connector wells, and stream modification (CGWB Table 5.3 Group-III Alluvium)'}."
        )
    else:
        core = (
            f"1) Initiate Atal Jal Gram Panchayat Water Security Plan water budgeting and 10-20% extraction moderation{stage_note}{slope_note}{corr_note}. "
            f"2) Inspect existing {'check dams, gully plugs, and recharge shafts along basalt lineaments' if is_basalt else 'alluvial recharge pits and irrigation schedules'} prior to next rainfall event."
        )
    return f"{core} Grounded references: {cit_refs}."
