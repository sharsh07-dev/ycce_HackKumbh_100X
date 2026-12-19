"""Real CSV and ReportLab PDF reporting suite for district briefs, QC audits, forecasts, and officer outcomes."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    Alert,
    AlertEvidence,
    ExtractionAssessment,
    FieldReport,
    ForecastRun,
    OfficerTicket,
    Outcome,
    QCEvent,
    RechargeAssessment,
    RiskAssessment,
    Station,
    ValidatedReading,
)


def _header_styles():
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("AquaTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#111116"), spaceAfter=4)
    sub_st = ParagraphStyle("AquaSub", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#6B6670"), spaceAfter=10)
    h2_st = ParagraphStyle("AquaH2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor("#8B5CF6"), spaceBefore=8, spaceAfter=4)
    body_st = ParagraphStyle("AquaBody", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#111116"))
    return title_st, sub_st, h2_st, body_st


def _styled_table(rows: List[List[str]], col_widths=None) -> Table:
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0E0E12")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#F472B6")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#ECE2E7")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FDF7F9")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    return tbl


def export_stations_csv(db: Session) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "station_code", "name", "district", "taluka", "aquifer_type", "specific_yield",
        "latest_valid_depth_m", "risk_level", "stage_of_extraction_pct", "cgwb_category",
        "extraction_status", "water_table_slope_m_per_day", "daily_recharge_index",
        "rainfall_correlation_r", "rainfall_lag_days", "latest_qc_faults",
        "warning_threshold_m", "critical_threshold_m",
    ])
    stations = db.execute(select(Station).order_by(Station.station_code.asc())).scalars().all()
    for st in stations:
        latest_val = db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == st.id, ValidatedReading.qc_status == "VALID")
            .order_by(ValidatedReading.timestamp.desc())
            .limit(1)
        ).scalar_one_or_none()
        latest_risk = db.execute(
            select(RiskAssessment).where(RiskAssessment.station_id == st.id).order_by(RiskAssessment.assessed_at.desc()).limit(1)
        ).scalar_one_or_none()
        latest_ext = db.execute(
            select(ExtractionAssessment).where(ExtractionAssessment.station_id == st.id).order_by(ExtractionAssessment.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        latest_rech = db.execute(
            select(RechargeAssessment).where(RechargeAssessment.station_id == st.id).order_by(RechargeAssessment.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        fault_cnt = len(
            db.execute(select(QCEvent.id).where(QCEvent.station_id == st.id, QCEvent.event_category.in_(["SENSOR_FAULT", "COMBINED"]))).scalars().all()
        )
        w.writerow([
            st.station_code,
            st.name,
            st.district,
            st.taluka,
            st.aquifer_type,
            st.specific_yield,
            round(latest_val.validated_value_m_bgl, 3) if (latest_val and latest_val.validated_value_m_bgl is not None) else "",
            latest_risk.depletion_risk_level if latest_risk else "UNASSESSED",
            latest_ext.stage_of_extraction_pct if (latest_ext and latest_ext.stage_of_extraction_pct is not None) else (st.assessment_unit.stage_of_extraction_pct if st.assessment_unit else ""),
            latest_ext.extraction_category if latest_ext else (st.assessment_unit.official_category if st.assessment_unit else "UNKNOWN"),
            latest_ext.data_status if latest_ext else ("OFFICIAL" if (st.assessment_unit and st.assessment_unit.stage_of_extraction_pct) else "UNKNOWN"),
            round(latest_rech.water_table_slope_m_per_day, 4) if latest_rech else "",
            round(latest_rech.daily_recharge_index, 1) if latest_rech else "",
            round(latest_rech.rainfall_correlation_r, 3) if (latest_rech and latest_rech.rainfall_correlation_r is not None) else "",
            latest_rech.rainfall_lag_days if (latest_rech and latest_rech.rainfall_lag_days is not None) else "",
            fault_cnt,
            st.warning_threshold_m,
            st.critical_threshold_m,
        ])
    return buf.getvalue()


def export_qc_audit_csv(db: Session, station_code: Optional[str] = None) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "station_code", "timestamp", "raw_value_m_bgl", "validated_value_m_bgl",
        "qc_status", "fault_type", "sensor_fault_score", "depletion_score",
        "forecast_eligible", "detection_method", "rule_version", "reason",
    ])
    q = select(ValidatedReading).order_by(ValidatedReading.timestamp.desc()).limit(5000)
    if station_code:
        q = select(ValidatedReading).where(ValidatedReading.station_code == station_code).order_by(ValidatedReading.timestamp.desc()).limit(5000)
    for r in db.execute(q).scalars().all():
        w.writerow([
            r.station_code,
            r.timestamp.isoformat(),
            r.raw_value_m_bgl,
            r.validated_value_m_bgl,
            r.qc_status,
            r.fault_type,
            r.sensor_fault_score,
            r.depletion_score,
            r.forecast_eligible,
            r.detection_method,
            r.rule_version,
            r.reason,
        ])
    return buf.getvalue()


def export_tickets_csv(db: Session) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "ticket_code", "station_id", "risk_level", "location_label", "latitude", "longitude",
        "status", "sla_deadline", "recommended_intervention", "created_at",
    ])
    for t in db.execute(select(OfficerTicket).order_by(OfficerTicket.created_at.desc())).scalars().all():
        w.writerow([
            t.ticket_code,
            t.station_id,
            t.risk_level,
            t.location_label,
            t.latitude,
            t.longitude,
            t.status,
            t.sla_deadline.isoformat(),
            t.recommended_intervention,
            t.created_at.isoformat(),
        ])
    return buf.getvalue()


def export_district_priority_csv(db: Session, district: Optional[str] = None) -> str:
    """Export District/Block CGWB availability + priority-ranked villages with 7d/1m/6m forecasts and recommendations."""
    from app.services.decision_support.policymaker_brief import build_policymaker_decision_brief

    brief = build_policymaker_decision_brief(db, district=district)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "priority_rank", "priority_tier", "priority_score", "village_name", "station_code",
        "taluka_block", "district", "aquifer_type", "latest_valid_depth_m",
        "forecast_7d_m", "forecast_1m_m", "forecast_6m_m",
        "stage_of_extraction_pct", "extraction_category", "extraction_data_status",
        "estimated_recharge_mm", "risk_level", "indicative_budget_lakhs_inr",
        "recommended_intervention", "policy_citation", "intervention_status",
    ])
    for v in brief["village_priority_ranking"]:
        fc = v["forecasts"]
        er = v["extraction_recharge"]
        cits = v["policy_citations"]
        cit_str = f"{cits[0]['document_title']} ({cits[0]['section']} p.{cits[0]['page_number']})" if cits else ""
        w.writerow([
            v["priority_rank"],
            v["priority_tier"],
            v["priority_score"],
            v["village_name"],
            v["station_code"],
            v["taluka"],
            v["district"],
            v["aquifer_type"],
            v["latest_valid_depth_m"],
            fc.get("7d", {}).get("predicted_depth_m", ""),
            fc.get("1m", {}).get("predicted_depth_m", ""),
            fc.get("6m", {}).get("predicted_depth_m", ""),
            er.get("stage_of_extraction_pct", ""),
            er.get("extraction_category", ""),
            er.get("extraction_data_status", ""),
            er.get("estimated_recharge_mm", ""),
            v["risk_level"],
            v["indicative_budget_lakhs_inr"],
            v["recommended_intervention"],
            cit_str,
            v["governance"].get("intervention_status") or "PENDING_APPROVAL",
        ])
    return buf.getvalue()


def generate_district_pdf_report(db: Session, district: Optional[str] = None) -> bytes:
    """Render a government-grade District Groundwater Crisis & Governance PDF report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    title_st, sub_st, h2_st, body_st = _header_styles()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    scope = district or "Nagpur & Vidarbha Region"

    story = [
        Paragraph(f"AquaSentinel AI — Regional Groundwater Situation & Crisis Brief ({scope})", title_st),
        Paragraph(
            f"Generated: {now_str} | Data Sources: DWLR 6-hourly streams, CGWB 2023 Assessment, Policy RAG | Model Version: v1.0.0 / qc-v1.0.0",
            sub_st,
        ),
    ]

    q = select(Station).order_by(Station.station_code.asc())
    if district:
        q = q.where(Station.district.ilike(f"%{district}%"))
    stations = db.execute(q).scalars().all()

    st_rows = [["Station", "Taluka", "Aquifer (Sy)", "Latest Valid (m)", "Risk Level", "Stage (%)"]]
    for st in stations:
        lv = db.execute(
            select(ValidatedReading).where(ValidatedReading.station_id == st.id, ValidatedReading.qc_status == "VALID").order_by(ValidatedReading.timestamp.desc()).limit(1)
        ).scalar_one_or_none()
        lr = db.execute(select(RiskAssessment).where(RiskAssessment.station_id == st.id).order_by(RiskAssessment.assessed_at.desc()).limit(1)).scalar_one_or_none()
        stage = st.assessment_unit.stage_of_extraction_pct if (st.assessment_unit and st.assessment_unit.stage_of_extraction_pct is not None) else None
        st_rows.append([
            st.station_code,
            st.taluka,
            f"{st.aquifer_type[:16]} ({st.specific_yield})",
            f"{lv.validated_value_m_bgl:.2f}" if (lv and lv.validated_value_m_bgl is not None) else "N/A",
            lr.depletion_risk_level if lr else "UNASSESSED",
            f"{stage:.1f}%" if stage is not None else "EST/UNK",
        ])

    story.append(Paragraph("1. Monitored DWLR Network Summary (QC-Validated)", h2_st))
    story.append(_styled_table(st_rows, col_widths=[28 * mm, 26 * mm, 42 * mm, 28 * mm, 28 * mm, 24 * mm]))
    story.append(Spacer(1, 6))

    # Policymaker District / Block Availability & Priority-Wise Villages
    from app.services.decision_support.policymaker_brief import build_policymaker_decision_brief

    brief = build_policymaker_decision_brief(db, district=district)
    blk_rows = [["Block (District)", "CGWB Category", "Extractable/Extracted (MCM)", "Stage (%)", "Avg Recharge", "6m Fcst"]]
    for b in brief["blocks"]:
        ext_pair = (
            f"{b['annual_extractable_resource_mcm']} / {b['annual_extraction_mcm']}"
            if b["annual_extractable_resource_mcm"] is not None
            else "EST / UNK"
        )
        blk_rows.append([
            f"{b['taluka']} ({b['district']})",
            b["cgwb_category"],
            ext_pair,
            f"{b['stage_of_extraction_pct']}% ({b['stage_data_status'][:3]})" if b["stage_of_extraction_pct"] is not None else "UNK",
            f"{b['avg_recharge_mm']} mm" if b["avg_recharge_mm"] is not None else "N/A",
            f"{b['avg_forecast_6m_m']} m" if b["avg_forecast_6m_m"] is not None else "N/A",
        ])
    story.append(Paragraph("1B. District & Block Availability, Critical/Over-Exploited Status", h2_st))
    story.append(_styled_table(blk_rows, col_widths=[38 * mm, 28 * mm, 36 * mm, 26 * mm, 24 * mm, 24 * mm]))
    story.append(Spacer(1, 6))

    vil_rows = [["Rank/Tier", "Village / Site (Block)", "Depth", "7d / 1m / 6m Fcst", "Stage %", "Budget (Est)"]]
    for v in brief["village_priority_ranking"][:10]:
        fc = v["forecasts"]
        f_str = f"{fc.get('7d', {}).get('predicted_depth_m', '-')}/{fc.get('1m', {}).get('predicted_depth_m', '-')}/{fc.get('6m', {}).get('predicted_depth_m', '-')}m"
        st_pct = v["extraction_recharge"]["stage_of_extraction_pct"]
        vil_rows.append([
            f"#{v['priority_rank']} {v['priority_tier']}",
            f"{v['village_name'][:26]} ({v['taluka']})",
            f"{v['latest_valid_depth_m']}m" if v["latest_valid_depth_m"] is not None else "-",
            f_str,
            f"{st_pct}%" if st_pct is not None else "UNK",
            f"Rs.{v['indicative_budget_lakhs_inr']}L",
        ])
    story.append(Paragraph("1C. Priority-Wise Villages Requiring Conservation Intervention", h2_st))
    story.append(_styled_table(vil_rows, col_widths=[26 * mm, 50 * mm, 18 * mm, 36 * mm, 22 * mm, 24 * mm]))
    story.append(Spacer(1, 6))

    alerts = db.execute(select(Alert).order_by(Alert.triggered_at.desc()).limit(8)).scalars().all()
    story.append(Paragraph("2. Active Crisis Alerts & Grounded Policy Citations", h2_st))
    if alerts:
        al_rows = [["Alert Title", "Category", "Risk", "Status", "Policy Reference"]]
        for al in alerts:
            ev = db.execute(select(AlertEvidence).where(AlertEvidence.alert_id == al.id).limit(1)).scalar_one_or_none()
            cit = f"{ev.document_title[:32]} (p.{ev.page_number})" if ev else "Sensor QC / Fallback"
            al_rows.append([al.title[:44], al.alert_category, al.risk_level, al.status, cit])
        story.append(_styled_table(al_rows, col_widths=[54 * mm, 28 * mm, 22 * mm, 24 * mm, 48 * mm]))
    else:
        story.append(Paragraph("No active crisis or sensor QC alerts recorded in this reporting window.", body_st))
    story.append(Spacer(1, 6))

    tickets = db.execute(select(OfficerTicket).order_by(OfficerTicket.created_at.desc()).limit(8)).scalars().all()
    story.append(Paragraph("3. Field Operations & Governance Tickets", h2_st))
    if tickets:
        tk_rows = [["Ticket Code", "Location", "Risk", "Status", "SLA Deadline"]]
        for t in tickets:
            tk_rows.append([t.ticket_code, t.location_label[:42], t.risk_level, t.status, t.sla_deadline.strftime("%Y-%m-%d %H:%M")])
        story.append(_styled_table(tk_rows, col_widths=[36 * mm, 58 * mm, 24 * mm, 28 * mm, 30 * mm]))
    else:
        story.append(Paragraph("No officer tickets logged yet.", body_st))

    story.append(Spacer(1, 8))
    story.append(Paragraph("4. Scientific Caveats & Limitations", h2_st))
    story.append(
        Paragraph(
            "All forecasts use strictly causal historical features with climatological weather assumptions (no future leakage). "
            "Quarantined sensor spikes/drift/flatlines are excluded from aquifer trends and forecasts. "
            "Where official CGWB block extraction volumes are absent, stage metrics are explicitly marked UNKNOWN or ESTIMATED.",
            body_st,
        )
    )

    doc.build(story)
    return buf.getvalue()


def generate_station_pdf_report(db: Session, station_code: str) -> bytes:
    """Render a detailed single-station dossier PDF."""
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise ValueError(f"Station {station_code} not found")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    title_st, sub_st, h2_st, body_st = _header_styles()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    story = [
        Paragraph(f"AquaSentinel AI — Station Hydrological Dossier: {st.station_code}", title_st),
        Paragraph(
            f"{st.name} | {st.taluka}, {st.district}, {st.state} | Aquifer: {st.aquifer_type} (Sy={st.specific_yield}) | Generated: {now_str}",
            sub_st,
        ),
    ]

    # Forecasts
    fc_rows = [["Horizon", "Model", "Latest Valid (m)", "Predicted End (m)", "Confidence", "Weather Assumption"]]
    for h_label in ("7d", "1m", "6m"):
        fr = db.execute(
            select(ForecastRun).where(ForecastRun.station_id == st.id, ForecastRun.horizon == h_label).order_by(ForecastRun.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        if fr:
            fc_rows.append([
                h_label,
                fr.model_name,
                f"{fr.latest_valid_observation_m:.2f}",
                f"{fr.predicted_end_depth_m:.2f}",
                fr.confidence_label,
                fr.weather_assumption[:42],
            ])
    story.append(Paragraph("1. Multi-Horizon Forecast Trajectory (7d / 1m / 6m)", h2_st))
    story.append(_styled_table(fc_rows, col_widths=[18 * mm, 32 * mm, 26 * mm, 28 * mm, 22 * mm, 50 * mm]))
    story.append(Spacer(1, 6))

    # Recharge & QC
    rech = db.execute(select(RechargeAssessment).where(RechargeAssessment.station_id == st.id).order_by(RechargeAssessment.created_at.desc()).limit(1)).scalar_one_or_none()
    ext = db.execute(select(ExtractionAssessment).where(ExtractionAssessment.station_id == st.id).order_by(ExtractionAssessment.created_at.desc()).limit(1)).scalar_one_or_none()
    qc_events = db.execute(select(QCEvent).where(QCEvent.station_id == st.id).order_by(QCEvent.created_at.desc()).limit(6)).scalars().all()
    story.append(Paragraph("2. Recharge & Extraction Summary", h2_st))
    stage_str = (
        f"{ext.stage_of_extraction_pct:.1f}% ({ext.extraction_category}, {ext.data_status})"
        if (ext and ext.stage_of_extraction_pct is not None)
        else f"INSUFFICIENT_DATA ({ext.extraction_category if ext else 'UNKNOWN'})"
    )
    if rech:
        corr_str = f"r={rech.rainfall_correlation_r:.3f}" if rech.rainfall_correlation_r is not None else "r=N/A"
        lag_str = f"{rech.rainfall_lag_days}d" if rech.rainfall_lag_days is not None else "N/A"
        wtf_str = f"{rech.estimated_wtf_recharge_mm:.1f} mm" if rech.estimated_wtf_recharge_mm is not None else "N/A"
        story.append(
            Paragraph(
                f"Water-Table Slope: {rech.water_table_slope_m_per_day:+.4f} m/day | Daily Recharge Index: {rech.daily_recharge_index:.1f}/100 | "
                f"Measured 90d Rise: {rech.measured_water_table_rise_m:.3f} m | Specific Yield: {rech.specific_yield_used} | "
                f"Estimated WTF Recharge: {wtf_str} | Rainfall (90d): {rech.rainfall_total_mm:.1f} mm ({corr_str}, lag={lag_str}) | "
                f"CGWB Extraction Stage: {stage_str}.",
                body_st,
            )
        )
    else:
        story.append(Paragraph(f"Insufficient seasonal history for 90-day WTF recharge calculation | CGWB Extraction Stage: {stage_str}.", body_st))

    story.append(Paragraph("3. Recent Sensor QC & Depletion Events", h2_st))
    if qc_events:
        q_rows = [["Timestamp", "Category", "Fault Type", "QC Status", "Fault Score", "Depl Score"]]
        for q in qc_events:
            q_rows.append([
                q.timestamp.strftime("%Y-%m-%d %H:%M"),
                q.event_category,
                q.fault_type,
                q.qc_status,
                f"{q.sensor_fault_score:.2f}",
                f"{q.depletion_score:.2f}",
            ])
        story.append(_styled_table(q_rows, col_widths=[34 * mm, 32 * mm, 38 * mm, 24 * mm, 24 * mm, 24 * mm]))
    else:
        story.append(Paragraph("No QC fault or crisis events logged.", body_st))

    doc.build(story)
    return buf.getvalue()
