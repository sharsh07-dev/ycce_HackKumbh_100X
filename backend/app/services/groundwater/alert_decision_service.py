"""
Risk Classification, Alert Lifecycle & Rule-Based Decision Support (Phases 5 & 7).
Separates sensor_fault alerts from depletion alerts, deduplicates by day/station/type,
generates explainable recommendations, and writes immutable audit_logs.
"""
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.groundwater import (
    AuditLog,
    GWAlert,
    GWStation,
    Recommendation,
    User,
)

VALID_ALERT_STATUSES = {
    "open",
    "under_review",
    "confirmed",
    "false_alarm",
    "action_recommended",
    "resolved",
}

# Maharashtra Groundwater Resource Assessment 2024 — Nagpur District (All 14 Assessed Units)
# Clearly labelled as Official 2024 Assessment context, distinct from live DWLR telemetry & station alerts.
MAHARASHTRA_2024_ASSESSMENT: Dict[str, Dict[str, Any]] = {
    "Katol": {
        "unit_no": 1,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Katol Block (Nagpur)",
        "category": "Critical",
        "stage_of_extraction_pct": 91.2,
        "annual_extractable_mcm": 94.5,
        "annual_extraction_mcm": 86.2,
        "note": "Official 2024 assessment-unit context; never blended into live station alert status.",
    },
    "Narkhed": {
        "unit_no": 2,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Narkhed Block (Nagpur)",
        "category": "Critical",
        "stage_of_extraction_pct": 92.4,
        "annual_extractable_mcm": 89.2,
        "annual_extraction_mcm": 82.4,
        "note": "Official 2024 assessment-unit context; orange belt high extraction zone.",
    },
    "Saoner": {
        "unit_no": 3,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Saoner Block (Nagpur)",
        "category": "Semi-Critical",
        "stage_of_extraction_pct": 76.4,
        "annual_extractable_mcm": 112.8,
        "annual_extraction_mcm": 86.2,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Kalmeshwar": {
        "unit_no": 4,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Kalmeshwar Block (Nagpur)",
        "category": "Semi-Critical",
        "stage_of_extraction_pct": 78.9,
        "annual_extractable_mcm": 82.6,
        "annual_extraction_mcm": 65.2,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Hingna": {
        "unit_no": 5,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Hingna Block (Nagpur)",
        "category": "Semi-Critical",
        "stage_of_extraction_pct": 74.1,
        "annual_extractable_mcm": 88.0,
        "annual_extraction_mcm": 65.2,
        "note": "Official 2024 assessment-unit context; peri-urban industrial/domestic zone.",
    },
    "Nagpur Rural": {
        "unit_no": 6,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Nagpur Rural Block (Nagpur)",
        "category": "Semi-Critical",
        "stage_of_extraction_pct": 73.5,
        "annual_extractable_mcm": 91.4,
        "annual_extraction_mcm": 67.2,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Parseoni": {
        "unit_no": 7,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Parseoni Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 54.6,
        "annual_extractable_mcm": 96.0,
        "annual_extraction_mcm": 52.4,
        "note": "Official 2024 assessment-unit context; Pench command area.",
    },
    "Ramtek": {
        "unit_no": 8,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Ramtek Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 49.5,
        "annual_extractable_mcm": 101.2,
        "annual_extraction_mcm": 50.1,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Mauda": {
        "unit_no": 9,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Mauda Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 56.2,
        "annual_extractable_mcm": 108.5,
        "annual_extraction_mcm": 61.0,
        "note": "Official 2024 assessment-unit context; eastern alluvial corridor.",
    },
    "Kamptee": {
        "unit_no": 10,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Kamptee Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 58.3,
        "annual_extractable_mcm": 104.0,
        "annual_extraction_mcm": 60.6,
        "note": "Official 2024 assessment-unit context; Kanhan alluvial recharge zone.",
    },
    "Umred": {
        "unit_no": 11,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Umred Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 52.8,
        "annual_extractable_mcm": 98.4,
        "annual_extraction_mcm": 52.0,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Bhiwapur": {
        "unit_no": 12,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Bhiwapur Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 44.8,
        "annual_extractable_mcm": 87.0,
        "annual_extraction_mcm": 39.0,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Kuhi": {
        "unit_no": 13,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Kuhi Block (Nagpur)",
        "category": "Safe",
        "stage_of_extraction_pct": 47.1,
        "annual_extractable_mcm": 92.4,
        "annual_extraction_mcm": 43.5,
        "note": "Official 2024 assessment-unit context; not live station status.",
    },
    "Nagpur City (Urban)": {
        "unit_no": 14,
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "source": "GSDA / CGWB Maharashtra Dynamic Groundwater Resource Assessment 2024",
        "assessment_unit": "Nagpur City (Urban Assessment Unit)",
        "category": "Semi-Critical",
        "stage_of_extraction_pct": 81.5,
        "annual_extractable_mcm": 76.0,
        "annual_extraction_mcm": 61.9,
        "note": "Official 2024 urban assessment unit; high impervious cover limits natural recharge.",
    },
}


class AlertDecisionService:
    def create_or_dedup_alert(
        self,
        db: Session,
        station: GWStation,
        alert_type: str,
        severity: str,
        trigger_reason: str,
        evidence: Dict[str, Any],
        risk_score: Optional[float] = None,
        is_synthetic: bool = False,
        dedup_suffix: Optional[str] = None,
    ) -> GWAlert:
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        dedup_key = f"{station.id}:{alert_type}:{dedup_suffix or today_str}:{'syn' if is_synthetic else 'obs'}"

        existing = db.execute(
            select(GWAlert).where(
                GWAlert.dedup_key == dedup_key,
                GWAlert.status.notin_(["resolved", "false_alarm"]),
            )
        ).scalar_one_or_none()

        if existing:
            existing.severity = severity
            existing.risk_score = risk_score
            existing.trigger_reason = trigger_reason
            existing.evidence_json = json.dumps(evidence)
            db.commit()
            db.refresh(existing)
            return existing

        alert = GWAlert(
            station_id=station.id,
            alert_type=alert_type,
            severity=severity,
            status="open",
            risk_score=risk_score,
            trigger_reason=trigger_reason,
            evidence_json=json.dumps(evidence),
            dedup_key=dedup_key,
            is_synthetic=is_synthetic,
        )
        db.add(alert)
        db.flush()

        # Generate deterministic rule-based recommendations
        recs = self._build_recommendations(station, alert_type, severity, trigger_reason, evidence)
        for rec in recs:
            db.add(
                Recommendation(
                    alert_id=alert.id,
                    station_id=station.id,
                    action_text=rec["action_text"],
                    rationale=rec["rationale"],
                    priority=rec["priority"],
                    status="pending",
                    evidence_json=json.dumps(rec.get("evidence", {})),
                )
            )

        db.commit()
        db.refresh(alert)
        return alert

    def _build_recommendations(
        self,
        station: GWStation,
        alert_type: str,
        severity: str,
        trigger_reason: str,
        evidence: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        recs: List[Dict[str, Any]] = []
        if alert_type == "sensor_fault":
            fault_types = evidence.get("fault_types", [])
            if "stuck" in fault_types:
                recs.append({
                    "action_text": f"Inspect DWLR logger & cable telemetry at {station.name} ({station.station_code}) for stuck transducer or frozen buffer.",
                    "rationale": "Repeated identical values across consecutive intervals indicate potential sensor lockup rather than real aquifer stability.",
                    "priority": "high" if severity in ("warning", "critical") else "medium",
                    "evidence": {"fault_types": fault_types, "trigger": trigger_reason},
                })
            elif "drift" in fault_types:
                recs.append({
                    "action_text": f"Perform manual steel-tape / electric sounder dip check at {station.name} to verify suspected sensor drift.",
                    "rationale": "Baseline shift flagged by CUSUM/rolling mean cannot be confirmed as aquifer depletion without physical dip calibration.",
                    "priority": "medium",
                    "evidence": {"fault_types": fault_types},
                })
            else:
                recs.append({
                    "action_text": f"Inspect sensor probe, power supply, and barometric vent at {station.name}; exclude flagged readings from depletion scoring.",
                    "rationale": "Isolated spikes, range violations, or missing telemetry packets are sensor/transmission anomalies—not verified groundwater depletion.",
                    "priority": "medium",
                    "evidence": {"fault_types": fault_types, "trigger": trigger_reason},
                })
        else:
            priority = "urgent" if severity == "critical" else "high" if severity == "warning" else "medium"
            recs.append({
                "action_text": f"Prioritize field dip verification and pumping-activity audit around {station.name} ({station.taluka or station.district}).",
                "rationale": f"Sustained groundwater-table deepening confirmed across QC-approved observations. {trigger_reason}",
                "priority": priority,
                "evidence": evidence,
            })
            breakdown = evidence.get("score_breakdown", {})
            if breakdown.get("nearby_agreement_20", 0) > 0:
                recs.append({
                    "action_text": f"Initiate taluka-level aquifer review for {station.taluka or station.district} with local GSDA unit.",
                    "rationale": "Concurrent water-table deepening observed across nearby stations within 40 km suggests area-wide stress rather than a localized well effect.",
                    "priority": priority,
                    "evidence": {"nearby_agreement_score": breakdown.get("nearby_agreement_20")},
                })
            if breakdown.get("rainfall_deficit_20", 0) > 0:
                recs.append({
                    "action_text": "Review local recharge structures and seasonal extraction advisories under dry rainfall conditions.",
                    "rationale": "Low 30-day cumulative rainfall reduces natural recharge recovery while extraction continues.",
                    "priority": "medium",
                    "evidence": {"rainfall_deficit_score": breakdown.get("rainfall_deficit_20")},
                })

        return recs

    def update_alert_status(
        self,
        db: Session,
        alert_id: str,
        new_status: str,
        user: User,
        assigned_to: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> GWAlert:
        if new_status not in VALID_ALERT_STATUSES:
            raise ValueError(f"Invalid alert status '{new_status}'. Allowed: {', '.join(sorted(VALID_ALERT_STATUSES))}")

        alert = db.execute(select(GWAlert).where(GWAlert.id == alert_id)).scalar_one_or_none()
        if not alert:
            raise LookupError(f"Alert '{alert_id}' not found.")

        before_state = json.dumps({"status": alert.status, "assigned_to": alert.assigned_to})
        alert.status = new_status
        if assigned_to is not None:
            alert.assigned_to = assigned_to or None
        after_state = json.dumps({"status": alert.status, "assigned_to": alert.assigned_to})

        db.add(
            AuditLog(
                user_id=user.id,
                entity_type="alert",
                entity_id=alert.id,
                action="status_update",
                before_value=before_state,
                after_value=after_state,
                reason=reason or f"Updated alert status to {new_status}",
            )
        )
        db.commit()
        db.refresh(alert)
        return alert

    def get_assessment_context(self, taluka: Optional[str]) -> Optional[Dict[str, Any]]:
        if not taluka:
            return None
        norm = taluka.strip().lower()
        if norm in ("nagpur urban", "nagpur city", "nagpur city (urban)"):
            return MAHARASHTRA_2024_ASSESSMENT.get("Nagpur City (Urban)")
        for key, val in MAHARASHTRA_2024_ASSESSMENT.items():
            if key.lower() == norm:
                return val
        return None

    def build_multilingual_advisory(
        self,
        station: Optional[GWStation],
        alert_type: str,
        severity: str,
        risk_score: Optional[float],
        action_text: str,
    ) -> Dict[str, Any]:
        st_name = station.name if station else "Monitoring Station"
        taluka = (station.taluka or station.district) if station else "Nagpur"
        score_str = f"{risk_score:.1f}/100" if risk_score is not None else "N/A"
        bhashini_configured = bool(settings.BHASHINI_API_KEY.strip() and settings.BHASHINI_USER_ID.strip())

        if alert_type == "sensor_fault":
            en_text = (
                f"Sensor Quality Alert at {st_name} ({taluka}): Anomalous reading isolated from depletion analytics. "
                f"Action: {action_text}"
            )
            mr_text = (
                f"{st_name} ({taluka}) येथे सेन्सर गुणवत्ता सूचना: संशयास्पद वाचन भूजल घट विश्लेषणातून वेगळे केले आहे. "
                f"कारवाई: सेन्सर प्रोब व लॉगरची तपासणी करावी; ही प्रत्यक्ष भूजल घट नाही."
            )
            hi_text = (
                f"{st_name} ({taluka}) में सेंसर गुणवत्ता चेतावनी: संदिग्ध रीडिंग को भूजल गिरावट विश्लेषण से अलग किया गया है। "
                f"कार्रवाई: सेंसर जांच व कैलिब्रेशन करें; यह वास्तविक भूजल गिरावट नहीं है।"
            )
        else:
            en_text = (
                f"Groundwater Depletion Alert ({severity.upper()}, Risk {score_str}) at {st_name} ({taluka}): "
                f"Sustained water-table decline verified on QC-valid readings. {action_text}"
            )
            mr_text = (
                f"{st_name} ({taluka}) येथे भूजल पातळी घट इशारा ({severity.upper()}, जोखीम {score_str}): "
                f"प्रमाणित निरीक्षणांमध्ये सातत्यपूर्ण घट आढळली आहे. प्राधान्याने क्षेत्रीय तपासणी व उपसा नोंदींची पडताळणी करावी."
            )
            hi_text = (
                f"{st_name} ({taluka}) में भूजल स्तर गिरावट चेतावनी ({severity.upper()}, जोखिम {score_str}): "
                f"मान्य रीडिंग में निरंतर गिरावट दर्ज की गई है। प्राथमिकता से क्षेत्रीय निरीक्षण और पंपिंग ऑडिट करें।"
            )

        return {
            "provider": "Bhashini ULCA" if bhashini_configured else "Bhashini-ready (Offline Fallback Active)",
            "bhashini_live_configured": bhashini_configured,
            "fallback_language": "en",
            "translations": {
                "en": en_text,
                "mr": mr_text,
                "hi": hi_text,
            },
        }
