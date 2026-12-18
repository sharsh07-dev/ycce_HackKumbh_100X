"""Policymaker Decision Brief service: district/block availability, critical/over-exploited flags, 7d/1m/6m forecasts, village priority ranking, and grounded CGWB citations."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    Alert,
    AlertEvidence,
    Aquifer,
    AssessmentUnit,
    ExtractionAssessment,
    FieldReport,
    ForecastRun,
    Intervention,
    OfficerTicket,
    Outcome,
    RechargeAssessment,
    RiskAssessment,
    Station,
    User,
    ValidatedReading,
)
from app.services.policy_rag.rag_engine import PolicyRAGEngine


RISK_PRIORITY_WEIGHT = {
    "EMERGENCY": 40.0,
    "CRITICAL": 32.0,
    "WARNING": 22.0,
    "WATCH": 12.0,
    "NORMAL": 4.0,
}


def _suggested_intervention_for_station(st: Station, risk_level: str, stage_pct: Optional[float]) -> Dict[str, Any]:
    lith = (st.aquifer_type or "").lower()
    if "basalt" in lith:
        action = (
            "Notify over-extraction curtailment under Maharashtra Groundwater Act 2009 Sec. 8, "
            "prioritize contour bunding & check-dam desiltation along weathered vesicular basalt zones (CGWB MAR Manual Sec. 5.2), "
            "and enforce 25% micro-irrigation shift for citrus/cotton borewells."
        )
        itype = "DECCAN_BASALT_RECHARGE_AND_REGULATION"
        budget = 24.0 if risk_level in {"CRITICAL", "EMERGENCY"} else 16.0
    elif "alluv" in lith:
        action = (
            "Establish Kanhan alluvial recharge shafts / spreading channels, regulate high-capacity riverfront extraction, "
            "and deploy Atal Jal village water-budgeting under Gram Panchayat rosters."
        )
        itype = "ALLUVIAL_MAR_AND_ROSTERING"
        budget = 18.0 if risk_level in {"CRITICAL", "EMERGENCY"} else 12.0
    else:
        action = (
            "Construct farm ponds and percolation tanks over permeable Gondwana sandstone outcrops and restrict dry-season pumping hours."
        )
        itype = "PERCOLATION_TANK_AND_DEMAND_MGMT"
        budget = 15.0 if risk_level in {"CRITICAL", "EMERGENCY"} else 10.0

    if stage_pct is not None and stage_pct >= 100.0:
        budget += 8.0
    elif risk_level in {"CRITICAL", "EMERGENCY"}:
        budget += 4.0

    return {
        "intervention_type": itype,
        "recommended_action": action,
        "indicative_budget_lakhs_inr": round(budget, 1),
    }


def _compute_priority_score(
    *,
    risk_level: str,
    latest_depth: Optional[float],
    warning_th: float,
    critical_th: float,
    forecast_6m_depth: Optional[float],
    stage_pct: Optional[float],
    has_open_alert: bool,
) -> Dict[str, Any]:
    risk_pts = RISK_PRIORITY_WEIGHT.get(risk_level.upper(), 4.0)

    headroom_pts = 0.0
    if latest_depth is not None:
        if latest_depth >= critical_th:
            headroom_pts = 25.0
        elif latest_depth >= warning_th:
            span = max(critical_th - warning_th, 1.0)
            headroom_pts = 12.0 + 13.0 * min(1.0, (latest_depth - warning_th) / span)
        elif latest_depth >= warning_th * 0.85:
            headroom_pts = 6.0

    forecast_pts = 0.0
    if latest_depth is not None and forecast_6m_depth is not None:
        projected_decline = max(0.0, forecast_6m_depth - latest_depth)
        forecast_pts = min(15.0, projected_decline * 3.5)
        if forecast_6m_depth >= critical_th and latest_depth < critical_th:
            forecast_pts = max(forecast_pts, 11.0)

    stage_pts = 0.0
    if stage_pct is not None:
        stage_pts = min(15.0, max(0.0, (stage_pct - 55.0) * 0.28))

    alert_pts = 5.0 if has_open_alert else 0.0
    total = round(min(100.0, risk_pts + headroom_pts + forecast_pts + stage_pts + alert_pts), 1)

    if total >= 65.0 or risk_level.upper() in {"CRITICAL", "EMERGENCY"}:
        tier = "P1 Immediate"
    elif total >= 45.0:
        tier = "P2 High"
    elif total >= 25.0:
        tier = "P3 Watch"
    else:
        tier = "P4 Routine"

    return {
        "priority_score": total,
        "priority_tier": tier,
        "score_breakdown": {
            "risk_severity_pts": round(risk_pts, 1),
            "threshold_proximity_pts": round(headroom_pts, 1),
            "forecast_6m_deficit_pts": round(forecast_pts, 1),
            "extraction_stage_pts": round(stage_pts, 1),
            "active_alert_bonus_pts": round(alert_pts, 1),
        },
    }


def build_policymaker_decision_brief(db: Session, district: Optional[str] = None) -> Dict[str, Any]:
    """Assemble comprehensive Policymaker view across blocks, critical areas, forecasts, villages, CGWB evidence, and interventions."""
    rag = PolicyRAGEngine()
    rag_cache: Dict[str, List[Dict[str, Any]]] = {}

    au_q = select(AssessmentUnit).order_by(AssessmentUnit.district.asc(), AssessmentUnit.taluka.asc())
    if district and district.lower() != "all":
        au_q = au_q.where(AssessmentUnit.district.ilike(f"%{district}%"))
    assessment_units = db.execute(au_q).scalars().all()

    st_q = select(Station).where(Station.is_active.is_(True)).order_by(Station.station_code.asc())
    if district and district.lower() != "all":
        st_q = st_q.where(Station.district.ilike(f"%{district}%"))
    stations = db.execute(st_q).scalars().all()

    # Exclude internal evaluation replay stations if user wants clean operational village list unless none else exist
    operational_stations = [s for s in stations if not s.station_code.startswith("ABL-")]

    # Pre-index latest records per station cleanly
    village_rows: List[Dict[str, Any]] = []
    station_by_unit: Dict[str, List[Dict[str, Any]]] = {}

    for st in operational_stations:
        lv = db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == st.id, ValidatedReading.qc_status == "VALID")
            .order_by(ValidatedReading.timestamp.desc())
            .limit(1)
        ).scalar_one_or_none()
        lr = db.execute(
            select(RiskAssessment).where(RiskAssessment.station_id == st.id).order_by(RiskAssessment.assessed_at.desc()).limit(1)
        ).scalar_one_or_none()
        lrech = db.execute(
            select(RechargeAssessment).where(RechargeAssessment.station_id == st.id).order_by(RechargeAssessment.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        lext = db.execute(
            select(ExtractionAssessment).where(ExtractionAssessment.station_id == st.id).order_by(ExtractionAssessment.created_at.desc()).limit(1)
        ).scalar_one_or_none()

        au = st.assessment_unit
        stage_pct = (
            lext.stage_of_extraction_pct
            if (lext and lext.stage_of_extraction_pct is not None)
            else (au.stage_of_extraction_pct if au else None)
        )
        ext_category = (
            lext.extraction_category
            if lext
            else (au.official_category if au else "UNKNOWN")
        )
        ext_status = (
            lext.data_status
            if lext
            else ("OFFICIAL" if (au and au.stage_of_extraction_pct is not None) else "UNKNOWN")
        )
        recharge_mm = lrech.estimated_wtf_recharge_mm if (lrech and lrech.estimated_wtf_recharge_mm is not None) else None
        slope_m_day = lrech.water_table_slope_m_per_day if (lrech and lrech.water_table_slope_m_per_day is not None) else None
        rain_corr = lrech.rainfall_correlation_r if (lrech and lrech.rainfall_correlation_r is not None) else None

        # Latest 7d / 1m / 6m forecasts
        latest_depth = round(lv.validated_value_m_bgl, 3) if (lv and lv.validated_value_m_bgl is not None) else None
        fc_map: Dict[str, Any] = {}
        for horizon in ("7d", "1m", "6m"):
            fr = db.execute(
                select(ForecastRun)
                .where(ForecastRun.station_id == st.id, ForecastRun.horizon == horizon)
                .order_by(ForecastRun.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if fr:
                delta = round(fr.predicted_end_depth_m - (latest_depth if latest_depth is not None else fr.latest_valid_observation_m), 2)
                fc_map[horizon] = {
                    "predicted_depth_m": round(fr.predicted_end_depth_m, 2),
                    "delta_m": delta,
                    "predicted_stage_pct": fr.predicted_stage_pct,
                    "model_name": fr.model_name,
                    "confidence_label": fr.confidence_label,
                    "input_cutoff": fr.input_cutoff.isoformat(),
                }

        # Open or latest crisis alert + intervention + ticket
        latest_alert = db.execute(
            select(Alert)
            .where(Alert.station_id == st.id, Alert.alert_category != "SENSOR_FAULT")
            .order_by(Alert.triggered_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        latest_intv = db.execute(
            select(Intervention).where(Intervention.station_id == st.id).order_by(Intervention.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        latest_tkt = db.execute(
            select(OfficerTicket).where(OfficerTicket.station_id == st.id).order_by(OfficerTicket.created_at.desc()).limit(1)
        ).scalar_one_or_none()

        risk_level = lr.depletion_risk_level if lr else "NORMAL"
        crisis_status = lr.crisis_status if lr else "Normal groundwater behaviour"
        has_open_alert = bool(latest_alert and latest_alert.status in {"OPEN", "ACKNOWLEDGED", "ESCALATED"})

        # Grounded CGWB / government evidence (reuse AlertEvidence when present, else cached PolicyRAGEngine query)
        citations: List[Dict[str, Any]] = []
        if latest_alert:
            evs = db.execute(select(AlertEvidence).where(AlertEvidence.alert_id == latest_alert.id).limit(3)).scalars().all()
            citations = [
                {
                    "document_title": e.document_title,
                    "issuing_authority": e.issuing_authority,
                    "document_date": e.document_date,
                    "page_number": e.page_number,
                    "section": e.section,
                    "supporting_excerpt": e.supporting_excerpt,
                    "source_url": e.source_url,
                }
                for e in evs
            ]
        if not citations:
            cache_key = f"{risk_level}|{st.aquifer_type}"
            if cache_key not in rag_cache:
                rag_cache[cache_key] = rag.retrieve_grounded_evidence(
                    db,
                    query_text=f"{st.aquifer_type} groundwater recharge regulation extraction {st.taluka} {risk_level}",
                    risk_level=risk_level,
                    aquifer_type=st.aquifer_type,
                    top_k=2,
                )
            citations = rag_cache[cache_key]

        fc6_depth = fc_map.get("6m", {}).get("predicted_depth_m")
        prio = _compute_priority_score(
            risk_level=risk_level,
            latest_depth=latest_depth,
            warning_th=st.warning_threshold_m,
            critical_th=st.critical_threshold_m,
            forecast_6m_depth=fc6_depth,
            stage_pct=stage_pct,
            has_open_alert=has_open_alert,
        )
        sugg = _suggested_intervention_for_station(st, risk_level, stage_pct)

        row_obj = {
            "station_id": st.id,
            "station_code": st.station_code,
            "village_name": st.name,
            "taluka": st.taluka,
            "district": st.district,
            "aquifer_type": st.aquifer_type,
            "specific_yield": st.specific_yield,
            "soil_type": st.soil_type,
            "land_use": st.land_use,
            "latest_valid_depth_m": latest_depth,
            "warning_threshold_m": st.warning_threshold_m,
            "critical_threshold_m": st.critical_threshold_m,
            "risk_level": risk_level,
            "crisis_status": crisis_status,
            "priority_score": prio["priority_score"],
            "priority_tier": prio["priority_tier"],
            "score_breakdown": prio["score_breakdown"],
            "forecasts": fc_map,
            "extraction_recharge": {
                "stage_of_extraction_pct": round(stage_pct, 1) if stage_pct is not None else None,
                "extraction_category": ext_category,
                "extraction_data_status": ext_status,
                "estimated_recharge_mm": round(recharge_mm, 1) if recharge_mm is not None else None,
                "daily_trend_m_per_day": round(slope_m_day, 4) if slope_m_day is not None else None,
                "rainfall_lag_correlation": round(rain_corr, 3) if rain_corr is not None else None,
            },
            "recommended_intervention_type": sugg["intervention_type"],
            "recommended_intervention": latest_alert.recommended_intervention if latest_alert else sugg["recommended_action"],
            "indicative_budget_lakhs_inr": sugg["indicative_budget_lakhs_inr"],
            "policy_citations": citations,
            "governance": {
                "open_alert_id": latest_alert.id if latest_alert else None,
                "alert_status": latest_alert.status if latest_alert else None,
                "intervention_id": latest_intv.id if latest_intv else None,
                "intervention_status": latest_intv.status if latest_intv else None,
                "ticket_code": latest_tkt.ticket_code if latest_tkt else None,
                "ticket_status": latest_tkt.status if latest_tkt else None,
            },
        }
        village_rows.append(row_obj)
        if st.assessment_unit_id:
            station_by_unit.setdefault(st.assessment_unit_id, []).append(row_obj)

    # Assign strict 1..N rank by priority_score descending (tiebreak: deeper vs critical)
    village_rows.sort(
        key=lambda r: (
            r["priority_score"],
            RISK_PRIORITY_WEIGHT.get(r["risk_level"], 0.0),
            r["extraction_recharge"]["stage_of_extraction_pct"] or 0.0,
        ),
        reverse=True,
    )
    for idx, vr in enumerate(village_rows, start=1):
        vr["priority_rank"] = idx

    # District & Block aggregation (Requirements #1 & #2 & #4)
    aquifers_by_id = {aq.id: aq.lithology for aq in db.execute(select(Aquifer)).scalars().all()}
    block_rows: List[Dict[str, Any]] = []
    critical_areas: List[Dict[str, Any]] = []
    for au in assessment_units:
        unit_stations = station_by_unit.get(au.id, [])
        res_mcm = au.annual_extractable_resource_mcm
        ext_mcm = au.annual_extraction_mcm
        balance_mcm = round(res_mcm - ext_mcm, 2) if (res_mcm is not None and ext_mcm is not None) else None

        # Telemetry stage fallback when official 2023 figure missing
        est_stages = [s["extraction_recharge"]["stage_of_extraction_pct"] for s in unit_stations if s["extraction_recharge"]["stage_of_extraction_pct"] is not None]
        stage_val = au.stage_of_extraction_pct if au.stage_of_extraction_pct is not None else (round(sum(est_stages) / len(est_stages), 1) if est_stages else None)
        stage_status = "OFFICIAL" if au.stage_of_extraction_pct is not None else ("ESTIMATED" if stage_val is not None else "UNKNOWN")

        depths = [s["latest_valid_depth_m"] for s in unit_stations if s["latest_valid_depth_m"] is not None]
        recharges = [s["extraction_recharge"]["estimated_recharge_mm"] for s in unit_stations if s["extraction_recharge"]["estimated_recharge_mm"] is not None]
        fc7s = [s["forecasts"]["7d"]["predicted_depth_m"] for s in unit_stations if "7d" in s["forecasts"]]
        fc1ms = [s["forecasts"]["1m"]["predicted_depth_m"] for s in unit_stations if "1m" in s["forecasts"]]
        fc6ms = [s["forecasts"]["6m"]["predicted_depth_m"] for s in unit_stations if "6m" in s["forecasts"]]

        worst_risk = "NORMAL"
        if unit_stations:
            worst_risk = max((s["risk_level"] for s in unit_stations), key=lambda rl: RISK_PRIORITY_WEIGHT.get(rl, 0.0))

        reasons: List[str] = []
        if au.official_category in {"Critical", "Over-Exploited"}:
            reasons.append(f"CGWB Official {au.official_category} ({au.stage_of_extraction_pct}%)")
        if worst_risk in {"CRITICAL", "EMERGENCY"}:
            reasons.append(f"Real-time DWLR {worst_risk} alert")
        elif worst_risk == "WARNING":
            reasons.append("Real-time DWLR WARNING threshold crossed")
        if stage_val is not None and stage_val > 90.0 and au.official_category not in {"Critical", "Over-Exploited"}:
            reasons.append(f"Telemetry estimated stage {stage_val}% (>90%)")

        is_crit = bool(
            au.official_category in {"Critical", "Over-Exploited"}
            or worst_risk in {"CRITICAL", "EMERGENCY"}
            or (stage_val is not None and stage_val > 90.0)
        )

        blk = {
            "unit_code": au.unit_code,
            "district": au.district,
            "taluka": au.taluka,
            "aquifer_type": aquifers_by_id.get(au.aquifer_id, "Mixed / Deccan Basalt"),
            "cgwb_category": au.official_category,
            "assessment_year": au.assessment_year,
            "source_reference": au.source_name,
            "annual_extractable_resource_mcm": res_mcm,
            "annual_extraction_mcm": ext_mcm,
            "net_available_balance_mcm": balance_mcm,
            "stage_of_extraction_pct": stage_val,
            "stage_data_status": stage_status,
            "monitored_villages": len(unit_stations),
            "worst_live_risk": worst_risk,
            "avg_valid_depth_m": round(sum(depths) / len(depths), 2) if depths else None,
            "avg_recharge_mm": round(sum(recharges) / len(recharges), 1) if recharges else None,
            "avg_forecast_7d_m": round(sum(fc7s) / len(fc7s), 2) if fc7s else None,
            "avg_forecast_1m_m": round(sum(fc1ms) / len(fc1ms), 2) if fc1ms else None,
            "avg_forecast_6m_m": round(sum(fc6ms) / len(fc6ms), 2) if fc6ms else None,
            "critical_or_overexploited": is_crit,
            "status_reasons": reasons or ["Within safe seasonal fluctuation bounds"],
        }
        block_rows.append(blk)
        if is_crit or worst_risk == "WARNING":
            critical_areas.append(blk)

    critical_areas.sort(
        key=lambda b: (
            1 if b["critical_or_overexploited"] else 0,
            b["stage_of_extraction_pct"] or 0.0,
            RISK_PRIORITY_WEIGHT.get(b["worst_live_risk"], 0.0),
        ),
        reverse=True,
    )

    interventions_data = list_interventions_with_monitoring(db, district=district)

    return {
        "district_scope": district or "All Districts (Nagpur & Vidarbha)",
        "summary": {
            "districts_count": len({b["district"] for b in block_rows}),
            "blocks_count": len(block_rows),
            "villages_monitored": len(village_rows),
            "critical_overexploited_blocks": sum(1 for b in block_rows if b["critical_or_overexploited"]),
            "p1_immediate_villages": sum(1 for v in village_rows if v["priority_tier"] == "P1 Immediate"),
            "p2_high_villages": sum(1 for v in village_rows if v["priority_tier"] == "P2 High"),
            "interventions_total": len(interventions_data),
            "interventions_approved_or_active": sum(1 for i in interventions_data if i["status"] in {"APPROVED", "IN_PROGRESS"}),
            "interventions_completed": sum(1 for i in interventions_data if i["status"] == "COMPLETED"),
        },
        "blocks": block_rows,
        "critical_and_overexploited_areas": critical_areas,
        "village_priority_ranking": village_rows,
        "interventions": interventions_data,
    }


def list_interventions_with_monitoring(db: Session, district: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return conservation interventions joined with village/block context, approver, and linked officer ticket outcome progress."""
    q = select(Intervention).order_by(Intervention.created_at.desc())
    if status:
        q = q.where(Intervention.status == status)
    rows = db.execute(q).scalars().all()
    out: List[Dict[str, Any]] = []
    for iv in rows:
        st = db.get(Station, iv.station_id)
        if district and district.lower() != "all" and st and district.lower() not in st.district.lower():
            continue
        approver = db.get(User, iv.approved_by_user_id) if iv.approved_by_user_id else None
        al = db.get(Alert, iv.alert_id) if iv.alert_id else None
        tkt = None
        if iv.alert_id:
            tkt = db.execute(select(OfficerTicket).where(OfficerTicket.alert_id == iv.alert_id).order_by(OfficerTicket.created_at.desc()).limit(1)).scalar_one_or_none()
        if tkt is None and st is not None:
            tkt = db.execute(select(OfficerTicket).where(OfficerTicket.station_id == st.id).order_by(OfficerTicket.created_at.desc()).limit(1)).scalar_one_or_none()

        reports = (
            db.execute(select(FieldReport).where(FieldReport.ticket_id == tkt.id).order_by(FieldReport.submitted_at.desc())).scalars().all()
            if tkt
            else []
        )
        outcome = db.execute(select(Outcome).where(Outcome.ticket_id == tkt.id)).scalar_one_or_none() if tkt else None

        out.append({
            "id": iv.id,
            "title": iv.title,
            "intervention_type": iv.intervention_type,
            "description": iv.description,
            "status": iv.status,
            "target_extraction_cut_pct": iv.target_extraction_cut_pct,
            "target_recharge_mm": iv.target_recharge_mm,
            "station_code": st.station_code if st else None,
            "village_name": st.name if st else None,
            "taluka": st.taluka if st else None,
            "district": st.district if st else None,
            "risk_level": al.risk_level if al else None,
            "approved_by": approver.full_name if approver else None,
            "approved_at": iv.approved_at.isoformat() if iv.approved_at else None,
            "created_at": iv.created_at.isoformat(),
            "monitoring": {
                "ticket_code": tkt.ticket_code if tkt else None,
                "ticket_status": tkt.status if tkt else None,
                "sla_deadline": tkt.sla_deadline.isoformat() if tkt else None,
                "field_reports_count": len(reports),
                "latest_supervisor_status": reports[0].supervisor_status if reports else None,
                "outcome_status": outcome.outcome_status if outcome else None,
                "water_level_change_m": outcome.water_level_change_m if outcome else None,
            },
        })
    return out
