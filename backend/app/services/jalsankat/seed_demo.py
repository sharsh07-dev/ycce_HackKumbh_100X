"""Explicitly labeled Yavatmal Drought Relief Demo Seeder & Demand Calculator (JalSankat Response OS)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import math
from typing import Any, Dict, List
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.domain import AuditLog, User
from app.models.jalsankat import (
    AllocationItem,
    AllocationPlan,
    CitizenReport,
    DeliveryVerification,
    ReliefAlert,
    ReliefFieldReport,
    ReliefFieldTask,
    ReliefVillage,
    ReliefWaterSource,
    RestorationProject,
    Tanker,
    TankerTrip,
    VillageWaterDemand,
    WaterSourceMeasurement,
)

logger = logging.getLogger("jalsankat.seed")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def recalculate_village_demand(village: ReliefVillage, demand: VillageWaterDemand) -> VillageWaterDemand:
    """Recompute drinking, livestock, agricultural demand, deficit, coverage & vulnerability score cleanly."""
    drinking = round(float(village.population) * float(demand.lpcd_norm), 1)
    livestock = round(float(village.livestock_count) * float(demand.livestock_lpcd), 1)
    agri = round(float(village.agricultural_area_ha) * 180.0, 1)  # Kept strictly separate from essential demand
    essential = drinking + livestock

    verified_supply = float(demand.verified_available_supply_l)
    deficit = max(0.0, round(essential - verified_supply, 1))
    cov_pct = round(min(100.0, (verified_supply / max(1.0, essential)) * 100.0), 1)

    # Multi-factor vulnerability score (0..100) with transparent reason breakdown
    deficit_ratio = deficit / max(1.0, essential)
    pop_score = min(20.0, (village.population / 2500.0) * 20.0)
    dur_score = min(15.0, (demand.shortage_duration_days / 21.0) * 15.0)
    alt_penalty = 15.0 if village.alternative_sources_count == 0 else (7.0 if village.alternative_sources_count == 1 else 2.0)
    tanker_penalty = 0.0 if village.tanker_accessible else 10.0
    vuln_hh_score = min(10.0, (village.vulnerable_households / max(1, village.households)) * 30.0)
    score = round(min(100.0, deficit_ratio * 35.0 + pop_score + dur_score + alt_penalty + tanker_penalty + vuln_hh_score), 1)

    reasons: List[str] = [
        f"Essential water deficit: {round(deficit / 1000.0, 1)} kL/day ({cov_pct}% coverage against {demand.lpcd_norm} LPCD norm)",
        f"Population impacted: {village.population:,} citizens ({village.vulnerable_households} vulnerable households)",
        f"Ongoing shortage duration: {demand.shortage_duration_days} days with {village.alternative_sources_count} alternate local source(s)",
    ]
    if not village.tanker_accessible:
        reasons.append("Limited road accessibility increases emergency prioritization")

    if cov_pct < 35.0 or score >= 75.0:
        priority = "CRITICAL"
    elif cov_pct < 60.0 or score >= 55.0:
        priority = "HIGH"
    elif cov_pct < 85.0 or score >= 35.0:
        priority = "MODERATE"
    else:
        priority = "LOW"

    demand.drinking_demand_l_day = drinking
    demand.livestock_demand_l_day = livestock
    demand.agricultural_demand_l_day = agri
    demand.total_essential_demand_l_day = essential
    demand.water_deficit_l = deficit
    demand.coverage_pct = cov_pct
    demand.vulnerability_score = score
    demand.priority_level = priority
    demand.priority_reasons = reasons
    demand.assumptions_json = {
        "lpcd_norm": demand.lpcd_norm,
        "livestock_lpcd": demand.livestock_lpcd,
        "policy_basis": "Jal Jeevan Mission configurable emergency allocation norm (drinking + livestock prioritized before agri)",
    }
    demand.updated_at = _utcnow()
    return demand


def ensure_jalsankat_demo_seeded(db: Session, *, force_reset: bool = False) -> Dict[str, int]:
    """Seed realistic, explicitly labeled DEMO_SAMPLE drought relief scenario in Yavatmal, Vidarbha."""
    existing = int(db.execute(select(func.count(ReliefVillage.id))).scalar_one())
    if existing > 0 and not force_reset:
        return {"villages": existing, "seeded_fresh": 0}

    if force_reset:
        for model in (
            ReliefAlert,
            RestorationProject,
            ReliefFieldReport,
            ReliefFieldTask,
            DeliveryVerification,
            TankerTrip,
            Tanker,
            AllocationItem,
            AllocationPlan,
            CitizenReport,
            WaterSourceMeasurement,
            ReliefWaterSource,
            VillageWaterDemand,
            ReliefVillage,
        ):
            db.execute(delete(model))
        db.flush()

    officer_u = db.execute(select(User).where(User.username == "officer")).scalar_one_or_none()
    wro_u = db.execute(select(User).where(User.username == "water_officer")).scalar_one_or_none()
    tanker_u = db.execute(select(User).where(User.username == "tanker_op")).scalar_one_or_none()
    citizen_u = db.execute(select(User).where(User.username == "citizen_farmer")).scalar_one_or_none()
    admin_u = db.execute(select(User).where(User.username == "district_admin")).scalar_one_or_none()

    # 1. Five realistic drought-stressed villages in Yavatmal District (coordinates from Vidarbha talukas)
    village_specs = [
        ("JS-VIL-WNI", "Wani Pimpri", "Wani", "Yavatmal", 20.0621, 78.9514, 1850, 410, 68, 260, 145.0, True, 0, 55.0, 22000.0, 16),
        ("JS-VIL-RLG", "Ralegaon Khurd", "Ralegaon", "Yavatmal", 20.4152, 78.5236, 1420, 315, 52, 210, 110.0, True, 1, 55.0, 36000.0, 12),
        ("JS-VIL-KLM", "Kalamb Shelgaon", "Kalamb", "Yavatmal", 20.4492, 78.3274, 1180, 260, 40, 165, 95.0, True, 1, 55.0, 48000.0, 9),
        ("JS-VIL-KLP", "Kelapur Umri", "Kelapur", "Yavatmal", 20.0258, 78.5564, 960, 215, 45, 190, 130.0, True, 0, 40.0, 12000.0, 19),
        ("JS-VIL-GHT", "Ghatanji Sawali", "Ghatanji", "Yavatmal", 20.1375, 78.3130, 1620, 355, 48, 240, 160.0, True, 2, 55.0, 69000.0, 5),
    ]

    v_map: Dict[str, ReliefVillage] = {}
    for (vcode, nm, tal, dist, lat, lon, pop, hh, vhh, ls, agri_ha, t_acc, alt_cnt, lpcd, sup, dur) in village_specs:
        v = ReliefVillage(
            village_code=vcode,
            name=nm,
            taluka_name=tal,
            district_name=dist,
            latitude=lat,
            longitude=lon,
            population=pop,
            households=hh,
            vulnerable_households=vhh,
            livestock_count=ls,
            agricultural_area_ha=agri_ha,
            tanker_accessible=t_acc,
            alternative_sources_count=alt_cnt,
            data_provenance="DEMO_SAMPLE",
        )
        db.add(v)
        db.flush()
        dem = VillageWaterDemand(
            village_id=v.id,
            lpcd_norm=lpcd,
            livestock_lpcd=30.0,
            verified_available_supply_l=sup,
            existing_storage_l=round(sup * 0.4, 1),
            shortage_duration_days=dur,
            data_provenance="DEMO_SAMPLE",
            last_verified_at=_utcnow() - timedelta(hours=6),
        )
        recalculate_village_demand(v, dem)
        db.add(dem)
        v_map[vcode] = v

    # 2. Varied Water Sources (verified available, limited, damaged, dry & unverified)
    src_specs = [
        ("JS-SRC-BEM", "Bembla Reservoir Tanker Filling Point", "filling_station", v_map["JS-VIL-KLM"].id, "Kalamb", 20.4710, 78.2680, "Vidarbha Irrigation Dev. Corp", 450000.0, 185000.0, 140000.0, "POTABLE", "AVAILABLE", "VERIFIED", 1),
        ("JS-SRC-WNI", "Wani Government Regional Storage Tank", "storage_tank", v_map["JS-VIL-WNI"].id, "Wani", 20.0785, 78.9320, "Maharashtra Jeevan Pradhikaran", 120000.0, 68000.0, 55000.0, "POTABLE", "AVAILABLE", "VERIFIED", 1),
        ("JS-SRC-RLG", "Ralegaon Public Dug Well #2", "gov_well", v_map["JS-VIL-RLG"].id, "Ralegaon", 20.4020, 78.5380, "Gram Panchayat / GSDA", 65000.0, 26000.0, 22000.0, "POTABLE", "LIMITED", "VERIFIED", 2),
        ("JS-SRC-DMG", "Kelapur Community Borewell (Casing Damaged)", "public_borewell", v_map["JS-VIL-KLP"].id, "Kelapur", 20.0310, 78.5490, "Zilla Parishad Rural Water Supply", 45000.0, 0.0, 0.0, "UNTESTED", "DAMAGED", "VERIFIED", 14),
        ("JS-SRC-DRY", "Ghatanji Village Percolation Pond (Dried)", "village_pond", v_map["JS-VIL-GHT"].id, "Ghatanji", 20.1450, 78.3210, "Soil & Water Conservation Dept", 180000.0, 0.0, 0.0, "NON_POTABLE_AGRI", "DRY", "VERIFIED", 10),
        ("JS-SRC-PVT", "Private Farm Well (Pending Inspection)", "authorized_private_well", v_map["JS-VIL-WNI"].id, "Wani", 20.0550, 78.9610, "Private Owner Agreement Pending", None, None, None, "UNTESTED", "UNVERIFIED", "PENDING", 30),
    ]

    s_map: Dict[str, ReliefWaterSource] = {}
    for (scode, nm, stype, vid, tal, lat, lon, dept, cap, avail, sust, qual, op, ver, days_ago) in src_specs:
        ws = ReliefWaterSource(
            source_code=scode,
            name=nm,
            source_type=stype,
            village_id=vid,
            district_name="Yavatmal",
            taluka_name=tal,
            latitude=lat,
            longitude=lon,
            owner_department=dept,
            total_capacity_l=cap,
            available_volume_l=avail,
            sustainable_limit_l_day=sust,
            extracted_today_l=0.0,
            water_quality_status=qual,
            operational_status=op,
            verification_status=ver,
            last_inspection_at=_utcnow() - timedelta(days=days_ago),
            stale_flag=days_ago > 15,
            data_provenance="DEMO_SAMPLE",
        )
        db.add(ws)
        db.flush()
        db.add(
            WaterSourceMeasurement(
                source_id=ws.id,
                available_volume_l=avail,
                water_quality_status=qual,
                operational_status=op,
                measured_by_user_id=wro_u.id if wro_u else None,
                notes=f"Initial demo baseline inspection ({ver}, {op}).",
            )
        )
        s_map[scode] = ws

    # 3. Two Yavatmal Water Tankers (Explicitly labeled SIMULATED_DEMO GPS)
    t1 = Tanker(
        registration_no="MH-29-TK-101",
        capacity_l=12000.0,
        district_name="Yavatmal",
        operator_user_id=tanker_u.id if tanker_u else None,
        operator_name="Ramesh Chavan",
        operator_phone="+91-9823011101",
        current_lat=20.3888,
        current_lon=78.1204,
        is_available=True,
        operational_status="ACTIVE",
        gps_mode="SIMULATED_DEMO",
        data_provenance="DEMO_SAMPLE",
    )
    t2 = Tanker(
        registration_no="MH-29-TK-204",
        capacity_l=10000.0,
        district_name="Yavatmal",
        operator_user_id=tanker_u.id if tanker_u else None,
        operator_name="Mahesh Pawar",
        operator_phone="+91-9823011204",
        current_lat=20.4310,
        current_lon=78.4120,
        is_available=True,
        operational_status="ACTIVE",
        gps_mode="SIMULATED_DEMO",
        data_provenance="DEMO_SAMPLE",
    )
    db.add_all([t1, t2])
    db.flush()

    # 4. Two Citizen Complaints + Field Tasks + 1 Restoration Project + Rule Alerts
    rep1 = CitizenReport(
        complaint_code="JS-CMP-YAV-101",
        reporter_user_id=citizen_u.id if citizen_u else None,
        reporter_name_masked="S*** J***",
        reporter_phone_masked="******7410",
        village_id=v_map["JS-VIL-WNI"].id,
        village_name="Wani Pimpri",
        district_name="Yavatmal",
        latitude=20.0621,
        longitude=78.9514,
        category="drinking_shortage",
        affected_households=110,
        estimated_requirement_l=32000.0,
        description="Handpumps dried up in Dalit Basti & Ward 3; drinking supply down below 25 LPCD for 16 days.",
        status="VERIFIED",
        assigned_officer_id=officer_u.id if officer_u else None,
        data_provenance="DEMO_SAMPLE",
    )
    rep2 = CitizenReport(
        complaint_code="JS-CMP-YAV-102",
        reporter_user_id=citizen_u.id if citizen_u else None,
        reporter_name_masked="V*** K***",
        reporter_phone_masked="******3902",
        village_id=v_map["JS-VIL-KLP"].id,
        village_name="Kelapur Umri",
        district_name="Yavatmal",
        latitude=20.0258,
        longitude=78.5564,
        category="failed_borewell",
        affected_households=75,
        estimated_requirement_l=18000.0,
        description="Community borewell motor & rising main casing collapsed; urgent tanker relief and repair needed.",
        status="ASSIGNED",
        assigned_officer_id=officer_u.id if officer_u else None,
        data_provenance="DEMO_SAMPLE",
    )
    db.add_all([rep1, rep2])
    db.flush()

    db.add_all(
        [
            ReliefFieldTask(
                task_code="JS-TSK-101",
                assigned_officer_id=officer_u.id if officer_u else None,
                village_id=v_map["JS-VIL-KLP"].id,
                report_id=rep2.id,
                source_id=s_map["JS-SRC-DMG"].id,
                district_name="Yavatmal",
                latitude=20.0310,
                longitude=78.5490,
                task_category="inspect_borewell",
                priority="CRITICAL",
                description="Verify collapsed borewell casing at Kelapur Umri & assess immediate alternative tanker unloading point.",
                deadline_at=_utcnow() + timedelta(hours=12),
                status="ASSIGNED",
            ),
            ReliefFieldTask(
                task_code="JS-TSK-102",
                assigned_officer_id=officer_u.id if officer_u else None,
                village_id=v_map["JS-VIL-WNI"].id,
                report_id=rep1.id,
                source_id=s_map["JS-SRC-PVT"].id,
                district_name="Yavatmal",
                latitude=20.0550,
                longitude=78.9610,
                task_category="verify_water_quality",
                priority="HIGH",
                description="Test potability & measure drawdown of private farm well before authorizing emergency requisition.",
                deadline_at=_utcnow() + timedelta(hours=24),
                status="IN_PROGRESS",
            ),
        ]
    )

    db.add(
        RestorationProject(
            project_code="JS-RST-YAV-01",
            source_id=s_map["JS-SRC-DMG"].id,
            district_name="Yavatmal",
            location_name="Kelapur Umri Community Borewell",
            issue_type="non_op_borewell",
            condition_assessment="Submersible assembly jammed at 42m; MS casing fractured near weathered basalt contact.",
            proposed_intervention="Re-bore sleeve casing, flush sediment column, install 3HP solar-hybrid pump & recharge trench.",
            estimated_cost_inr=245000.0,
            estimated_capacity_gain_l=45000.0,
            verified_recovered_capacity_l=None,
            priority_score=91.5,
            department="GSDA Yavatmal & Zilla Parishad RWSD",
            contractor_team="Vidarbha Hydro-Mech Squad #2",
            status="IN_PROGRESS",
            progress_pct=45,
            start_date="2026-12-15",
            expected_completion_date="2026-12-23",
            data_provenance="DEMO_SAMPLE",
        )
    )

    db.add_all(
        [
            ReliefAlert(
                alert_code="JS-ALT-CRIT-WNI",
                severity="CRITICAL",
                trigger_rule="VILLAGE_CRITICAL_SHORTAGE",
                location_label="Wani Pimpri, Yavatmal",
                district_name="Yavatmal",
                reason_en="Wani Pimpri drinking coverage dropped to 20.1% (16-day deficit; 0 alternate local sources).",
                reason_mr="वणी पिंपरी येथे पिण्याच्या पाण्याची उपलब्धता २०.१% वर आली आहे (१६ दिवसांचा तुटवडा).",
                reason_hi="वणी पिंपरी में पेयजल उपलब्धता 20.1% रह गई है (16 दिनों से कमी)।",
                triggering_measurement="Coverage 20.1% < 35% critical rule",
                recommended_action="Run OR-Tools Allocation & approve daily 12,000L tanker shuttles from Wani Storage Tank / Bembla.",
                assigned_authority="district_administrator",
                status="ACTIVE",
            ),
            ReliefAlert(
                alert_code="JS-ALT-DMG-KLP",
                severity="HIGH",
                trigger_rule="SOURCE_DAMAGED_OUTAGE",
                location_label="Kelapur Community Borewell, Yavatmal",
                district_name="Yavatmal",
                reason_en="Verified public borewell marked DAMAGED; excluded from allocation plans until restoration is verified.",
                reason_mr="केळापूर सार्वजनिक बोअरवेल खराब झाली आहे; दुरुस्ती प्रमाणित होईपर्यंत पाणी वाटपातून वगळली.",
                reason_hi="केलापुर सामुदायिक बोरवेल क्षतिग्रस्त है; मरम्मत सत्यापित होने तक आवंटन से बाहर रखा गया है।",
                triggering_measurement="operational_status=DAMAGED (0 L available)",
                recommended_action="Prioritize Kelapur Umri via tanker dispatch and accelerate JS-RST-YAV-01 pump rehabilitation.",
                assigned_authority="water_resource_officer",
                status="ACTIVE",
            ),
        ]
    )

    if admin_u:
        db.add(
            AuditLog(
                actor_user_id=admin_u.id,
                actor_role="district_administrator",
                action="JALSANKAT_DEMO_SEEDED",
                entity_type="jalsankat_demo",
                entity_id="yavatmal-demo",
                details={"villages": 5, "sources": 6, "tankers": 2, "provenance": "DEMO_SAMPLE"},
            )
        )

    db.commit()
    return {"villages": len(v_map), "sources": len(s_map), "tankers": 2, "seeded_fresh": 1}
