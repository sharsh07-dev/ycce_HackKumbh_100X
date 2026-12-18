"""Google OR-Tools constrained water-source-to-village allocation optimizer with Haversine & NetworkX."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import math
from typing import Any, Dict, List, Optional, Tuple
import uuid

from ortools.linear_solver import pywraplp
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import AuditLog, User
from app.models.jalsankat import (
    AllocationItem,
    AllocationPlan,
    ReliefAlert,
    ReliefVillage,
    ReliefWaterSource,
    Tanker,
    VillageWaterDemand,
)

logger = logging.getLogger("jalsankat.optimizer")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 2)


def run_water_allocation_optimization(
    db: Session,
    *,
    district_name: str = "Yavatmal",
    user: Optional[User] = None,
    tanker_capacity_l: Optional[float] = None,
) -> AllocationPlan:
    """Solve constrained LP allocation via Google OR-Tools maximizing weighted demand coverage & minimizing distance."""
    villages = db.execute(
        select(ReliefVillage, VillageWaterDemand)
        .join(VillageWaterDemand, ReliefVillage.id == VillageWaterDemand.village_id)
        .where(
            ReliefVillage.district_name == district_name,
            ReliefVillage.is_deleted.is_(False),
            VillageWaterDemand.water_deficit_l > 0,
        )
        .order_by(VillageWaterDemand.vulnerability_score.desc())
    ).all()

    sources = db.execute(
        select(ReliefWaterSource).where(
            ReliefWaterSource.district_name == district_name,
            ReliefWaterSource.is_deleted.is_(False),
            ReliefWaterSource.verification_status == "VERIFIED",
            ReliefWaterSource.operational_status.in_(["AVAILABLE", "LIMITED", "CRITICAL"]),
            ReliefWaterSource.water_quality_status == "POTABLE",
        )
    ).scalars().all()

    # Enforce strict scientific rules: never allocate unknown/zero/exceeded sustainable capacity
    eligible_sources: List[Tuple[ReliefWaterSource, float]] = []
    for s in sources:
        if s.available_volume_l is None or s.available_volume_l <= 0:
            continue
        sust_headroom = (
            max(0.0, float(s.sustainable_limit_l_day) - float(s.extracted_today_l))
            if s.sustainable_limit_l_day is not None
            else float(s.available_volume_l)
        )
        cap = min(float(s.available_volume_l), sust_headroom)
        if cap > 0:
            eligible_sources.append((s, cap))

    active_tankers = db.execute(
        select(Tanker).where(Tanker.district_name == district_name, Tanker.operational_status == "ACTIVE")
    ).scalars().all()
    avg_tanker_cap = tanker_capacity_l or (
        sum(t.capacity_l for t in active_tankers) / len(active_tankers) if active_tankers else 10000.0
    )

    total_deficit = sum(float(dem.water_deficit_l) for _, dem in villages)

    plan = AllocationPlan(
        allocation_code=f"JS-ALC-{district_name[:3].upper()}-{uuid.uuid4().hex[:6].upper()}",
        district_name=district_name,
        status="DRAFT",
        solver_engine="GOOGLE_OR_TOOLS_GLOP",
        total_essential_demand_l=round(total_deficit, 1),
        created_by_user_id=user.id if user else None,
    )
    db.add(plan)
    db.flush()

    if not villages or not eligible_sources:
        plan.total_allocated_l = 0.0
        plan.unresolved_shortage_l = round(total_deficit, 1)
        plan.notes = "No eligible verified potable water sources available for optimization."
        db.commit()
        db.refresh(plan)
        return plan

    solver = pywraplp.Solver.CreateSolver("GLOP")
    if solver is None:
        raise RuntimeError("Google OR-Tools GLOP linear solver unavailable")

    x_vars: Dict[Tuple[int, int], Any] = {}
    dist_mat: Dict[Tuple[int, int], float] = {}

    for si, (src, cap) in enumerate(eligible_sources):
        for vi, (vil, dem) in enumerate(villages):
            d_km = haversine_km(src.latitude, src.longitude, vil.latitude, vil.longitude)
            dist_mat[(si, vi)] = d_km
            x_vars[(si, vi)] = solver.NumVar(0.0, min(cap, float(dem.water_deficit_l)), f"x_{si}_{vi}")

    # Constraint 1: Source capacity & sustainable extraction limit
    for si, (_src, cap) in enumerate(eligible_sources):
        solver.Add(sum(x_vars[(si, vi)] for vi in range(len(villages))) <= cap)

    # Constraint 2: Do not over-allocate beyond village deficit
    for vi, (_vil, dem) in enumerate(villages):
        solver.Add(sum(x_vars[(si, vi)] for si in range(len(eligible_sources))) <= float(dem.water_deficit_l))

    # Objective: Maximize weighted coverage (priority/vulnerability) minus transport distance cost
    objective = solver.Objective()
    for si in range(len(eligible_sources)):
        for vi, (_vil, dem) in enumerate(villages):
            weight = 100.0 + float(dem.vulnerability_score) * 2.5 - dist_mat[(si, vi)] * 0.45
            objective.SetCoefficient(x_vars[(si, vi)], max(1.0, weight))
    objective.SetMaximization()

    status_code = solver.Solve()
    if status_code not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise RuntimeError(f"OR-Tools solver failed with status code {status_code}")

    total_alloc = 0.0
    total_dist = 0.0
    village_alloc_sum: Dict[int, float] = {vi: 0.0 for vi in range(len(villages))}

    for si, (src, _cap) in enumerate(eligible_sources):
        for vi, (vil, dem) in enumerate(villages):
            val = round(float(x_vars[(si, vi)].solution_value()), 1)
            if val < 100.0:  # ignore tiny numerical dust < 100L
                continue
            village_alloc_sum[vi] += val
            total_alloc += val
            d_km = dist_mat[(si, vi)]
            total_dist += d_km
            trips = max(1, math.ceil(val / max(1000.0, avg_tanker_cap)))
            rem = max(0.0, round(float(dem.water_deficit_l) - village_alloc_sum[vi], 1))
            db.add(
                AllocationItem(
                    allocation_id=plan.id,
                    village_id=vil.id,
                    source_id=src.id,
                    allocated_l=val,
                    remaining_shortage_l=rem,
                    distance_km=d_km,
                    tankers_required=trips,
                    priority_rank=vi + 1,
                    explanation=(
                        f"Matched verified potable source '{src.name}' ({d_km} km, {trips} tanker load(s) @ "
                        f"{int(avg_tanker_cap):,}L) for priority {dem.priority_level} village '{vil.name}' (score {dem.vulnerability_score})."
                    ),
                )
            )

    unresolved = max(0.0, round(total_deficit - total_alloc, 1))
    plan.total_allocated_l = round(total_alloc, 1)
    plan.unresolved_shortage_l = unresolved
    plan.total_distance_km = round(total_dist, 2)
    plan.notes = (
        f"OR-Tools GLOP optimized {len(villages)} deficient villages against {len(eligible_sources)} verified potable sources. "
        + (f"Unresolved shortage of {unresolved:,.0f} L remains due to verified source limits." if unresolved > 0 else "All essential deficits covered.")
    )

    if unresolved > 0:
        db.add(
            ReliefAlert(
                alert_code=f"JS-ALT-GAP-{uuid.uuid4().hex[:5].upper()}",
                severity="HIGH",
                trigger_rule="ALLOCATION_ESSENTIAL_SHORTAGE_UNRESOLVED",
                location_label=f"{district_name} District Allocation Plan",
                district_name=district_name,
                reason_en=f"Approved/draft plan {plan.allocation_code} leaves {unresolved:,.0f} L/day essential drinking deficit uncovered.",
                reason_mr=f"{district_name} जिल्ह्यात नियोजनानंतरही {unresolved:,.0f} लिटर पाण्याची कमतरता शिल्लक आहे.",
                reason_hi=f"{district_name} जिले में आवंटन के बाद भी {unresolved:,.0f} लीटर पेयजल कमी बनी हुई है।",
                triggering_measurement=f"Unresolved Deficit = {unresolved:,.0f} L",
                recommended_action="Verify pending private/gov sources or request inter-district railway/reservoir emergency supply.",
                assigned_authority="district_administrator",
                status="ACTIVE",
            )
        )

    if user:
        db.add(
            AuditLog(
                actor_user_id=user.id,
                actor_role=user.role.name if user.role else "district_administrator",
                action="JALSANKAT_ALLOCATION_OPTIMIZED",
                entity_type="js_allocation",
                entity_id=plan.id,
                details={
                    "district": district_name,
                    "allocated_l": plan.total_allocated_l,
                    "unresolved_shortage_l": unresolved,
                },
            )
        )

    db.commit()
    db.refresh(plan)
    return plan
