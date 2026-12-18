"""Generate unseen judge-like DWLR CSV test stream with both sensor faults and genuine depletion breach."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.evaluation.replay_engine import generate_unseen_scenario_payload


def create_unseen_stage_dataset(
    csv_out: Path,
    truth_out: Path,
    *,
    scenario_id: str = "combined_fault_and_depletion",
    station_code: str = "UNSEEN-NGP-STAGE-01",
) -> None:
    rows, truth = generate_unseen_scenario_payload(scenario_id, station_code=station_code, seed=2026)
    flat_rows = []
    for r in rows:
        meta = r.get("metadata", {})
        flat_rows.append({
            "station_id": r["station_id"],
            "timestamp": r["timestamp"],
            "water_level_depth_m": r["water_level_depth_m"],
            "discharge_lps": r["discharge_lps"],
            "rainfall_mm": r["rainfall_mm"],
            "temperature_c": r["temperature_c"],
            "evapotranspiration_mm": r["evapotranspiration_mm"],
            "battery_voltage": r["battery_voltage"],
            "signal_csq": r["signal_csq"],
            "unit": meta.get("unit", "m_bgl"),
            "timezone": meta.get("timezone", "UTC"),
            "latitude": meta.get("latitude", 21.105),
            "longitude": meta.get("longitude", 78.985),
            "aquifer_type": meta.get("aquifer_type", "Deccan Basalt"),
            "specific_yield": meta.get("specific_yield", 0.02),
            "well_depth_m": meta.get("well_depth_m", 70.0),
            "watch_threshold_m": meta.get("watch_threshold_m", 12.0),
            "warning_threshold_m": meta.get("warning_threshold_m", 14.8),
            "critical_threshold_m": meta.get("critical_threshold_m", 17.5),
            "emergency_threshold_m": meta.get("emergency_threshold_m", 21.0),
            "source": "unseen_judge_stream",
        })
    csv_out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(flat_rows).to_csv(csv_out, index=False)
    truth_out.write_text(json.dumps(truth, indent=2), encoding="utf-8")
    print(f"Created unseen stage CSV: {csv_out} ({len(flat_rows)} rows)")


if __name__ == "__main__":
    create_unseen_stage_dataset(
        PROJECT_ROOT / "data" / "evaluation" / "unseen_dwlr.csv",
        PROJECT_ROOT / "data" / "evaluation" / "unseen_dwlr_truth.json",
    )
