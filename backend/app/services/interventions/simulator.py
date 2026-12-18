"""Hydrogeological What-If Policy & Intervention Simulator (clearly marked as modelled scenario)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.domain import InterventionScenario, Station
from app.services.forecasting.forecaster import refresh_station_forecasts


def run_what_if_simulation(
    db: Session,
    *,
    station: Station,
    scenario_name: str,
    extraction_reduction_pct: float = 20.0,
    rainwater_harvesting_mm: float = 60.0,
    artificial_recharge_pct: float = 25.0,
    micro_irrigation_pct: float = 30.0,
    conservation_campaign_pct: float = 20.0,
    duration_days: int = 180,
    budget_lakhs_inr: float = 15.0,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Compare baseline 6m forecast trajectory against a bounded hydrological intervention scenario."""
    ext_cut = max(0.0, min(50.0, float(extraction_reduction_pct)))
    rwh_mm = max(0.0, min(300.0, float(rainwater_harvesting_mm)))
    mar_pct = max(0.0, min(100.0, float(artificial_recharge_pct)))
    micro_pct = max(0.0, min(100.0, float(micro_irrigation_pct)))
    cons_pct = max(0.0, min(100.0, float(conservation_campaign_pct)))
    dur = max(7, min(365, int(duration_days)))

    fc_res = refresh_station_forecasts(db, station, persist=False)
    h6 = fc_res.get("horizons", {}).get("6m")
    if not h6 or not h6.get("points"):
        raise ValueError(f"Insufficient validated data at {station.station_code} to simulate scenario.")

    baseline_pts = h6["points"]
    latest_depth = float(h6["latest_valid_observation_m"])
    sy = max(0.015, station.specific_yield)

    # Effective water-column recovery model (m):
    # - Reduced pumping slows future drawdown proportionally + micro-irrigation reduces demand further
    # - Artificial recharge & RWH augment storage scaled by specific yield & aquifer capture efficiency
    combined_demand_cut = min(0.65, (ext_cut / 100.0) * 0.70 + (micro_pct / 100.0) * 0.20 + (cons_pct / 100.0) * 0.10)
    # Recharge water depth added (m) = (RWH_mm * capture_eff / 1000) / Sy, damped by duration
    capture_eff = 0.25 + 0.35 * (mar_pct / 100.0)
    max_recharge_rise_m = min(3.5, (rwh_mm * capture_eff / 1000.0) / max(0.02, sy ** 0.75) * 0.12)

    baseline_traj: List[Dict[str, Any]] = []
    simulated_traj: List[Dict[str, Any]] = []
    for idx, pt in enumerate(baseline_pts):
        day_approx = int(round((idx + 1) / len(baseline_pts) * dur))
        b_depth = float(pt["predicted_depth_m"])
        b_delta = b_depth - latest_depth
        # If baseline is declining (b_delta > 0), demand cut attenuates drawdown; plus recharge rise
        attenuated_delta = b_delta * (1.0 - combined_demand_cut) if b_delta > 0 else b_delta * (1.0 + 0.15 * combined_demand_cut)
        progress = math.sqrt(min(1.0, day_approx / max(30.0, float(dur))))
        s_depth = max(0.8, round(latest_depth + attenuated_delta - max_recharge_rise_m * progress, 3))
        baseline_traj.append({"step": idx + 1, "date": pt["target_timestamp"][:10], "depth_m": round(b_depth, 3)})
        simulated_traj.append({"step": idx + 1, "date": pt["target_timestamp"][:10], "depth_m": s_depth})

    b_end = baseline_traj[-1]["depth_m"]
    s_end = simulated_traj[-1]["depth_m"]
    net_benefit_m = round(b_end - s_end, 3)

    summary = {
        "baseline_end_depth_m": b_end,
        "simulated_end_depth_m": s_end,
        "water_table_recovery_benefit_m": net_benefit_m,
        "combined_demand_cut_pct": round(combined_demand_cut * 100.0, 1),
        "estimated_cost_lakhs_inr": round(budget_lakhs_inr, 2),
        "cost_per_meter_saved_lakhs": round(budget_lakhs_inr / max(0.05, net_benefit_m), 2),
        "uncertainty_note": "Modelled screening scenario using aquifer specific yield and demand-elasticity proxy; not a calibrated 3D MODFLOW simulation.",
    }

    scen = InterventionScenario(
        station_id=station.id,
        district=station.district,
        scenario_name=scenario_name,
        parameters_json={
            "extraction_reduction_pct": ext_cut,
            "rainwater_harvesting_mm": rwh_mm,
            "artificial_recharge_pct": mar_pct,
            "micro_irrigation_pct": micro_pct,
            "conservation_campaign_pct": cons_pct,
            "duration_days": dur,
            "budget_lakhs_inr": budget_lakhs_inr,
        },
        baseline_trajectory=baseline_traj,
        simulated_trajectory=simulated_traj,
        summary_metrics=summary,
        is_modelled_scenario=True,
        created_by_user_id=user_id,
    )
    db.add(scen)
    db.flush()
    return {
        "scenario_id": scen.id,
        "station_code": station.station_code,
        "scenario_name": scenario_name,
        "is_modelled_scenario": True,
        "baseline_trajectory": baseline_traj,
        "simulated_trajectory": simulated_traj,
        "summary_metrics": summary,
    }
