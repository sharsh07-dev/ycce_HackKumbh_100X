"""Generate 11 standalone True/False DWLR demonstration CSVs covering every SDG-04 case."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "data" / "demo_cases"


def _base_row(
    station_id: str,
    ts_str: str,
    depth: float,
    *,
    discharge: float = 1.5,
    rain: float = 0.0,
    unit: str = "m_bgl",
    tz: str = "UTC",
    lat: float = 21.105,
    lon: float = 78.985,
    source: str = "demo_showcase_csv",
) -> dict:
    return {
        "station_id": station_id,
        "timestamp": ts_str,
        "water_level_depth_m": round(float(depth), 3),
        "discharge_lps": discharge,
        "rainfall_mm": rain,
        "temperature_c": 31.2,
        "evapotranspiration_mm": 5.0,
        "battery_voltage": 3.58,
        "signal_csq": 19,
        "unit": unit,
        "timezone": tz,
        "latitude": lat,
        "longitude": lon,
        "aquifer_type": "Deccan Basalt",
        "specific_yield": 0.02,
        "well_depth_m": 70.0,
        "watch_threshold_m": 12.0,
        "warning_threshold_m": 14.8,
        "critical_threshold_m": 17.5,
        "emergency_threshold_m": 21.0,
        "source": source,
    }


def _build_series(
    station_id: str,
    case: str,
    *,
    seed: int = 2026,
    base_depth: float = 11.4,
    lat: float = 21.105,
    lon: float = 78.985,
    start_dt: datetime | None = None,
) -> list[dict]:
    rng = np.random.default_rng(seed)
    start = start_dt or datetime(2026, 10, 4, 0, 0, tzinfo=timezone.utc)
    rows: list[dict] = []

    for i in range(48):
        ts = start + timedelta(hours=6 * i)
        ts_str = ts.isoformat().replace("+00:00", "Z")
        val = base_depth + 0.04 * np.sin(i * 0.5) + float(rng.normal(0, 0.02))
        discharge = 1.5
        unit = "m_bgl"
        tz = "UTC"

        if case == "normal":
            pass

        elif case == "isolated_spike_drop":
            if i == 26:
                val += 10.5  # False emergency spike (~22.1m)
            elif i == 35:
                val -= 9.8   # Sudden false drop (~1.7m)

        elif case == "sentinel_impossible_unit":
            if i == 20:
                val = -999.0  # Hardware missing sentinel
            elif i == 26:
                val = 9999.0  # Hardware overflow sentinel
            elif i == 32:
                val = -4.25   # Physically impossible negative depth
            elif i == 38:
                val = 1450.0  # Scale/unit mismatch (cm sent as m_bgl)

        elif case == "flatline":
            if 28 <= i <= 36:
                val = 11.425

        elif case == "sensor_drift":
            if i >= 22:
                val += 0.16 * (i - 21)
                discharge = 0.2

        elif case == "intermittent_instability":
            # Rapid +/- oscillation (>0.35m alternating sign, step delta <2.0m) so L2_oscillation_flip triggers
            osc = {28: 0.75, 29: -0.75, 30: 0.85, 31: -0.80, 32: 0.85, 33: -0.80, 34: 0.85, 35: -0.75}
            if i in osc:
                val += osc[i]

        elif case == "missing_gaps_dup":
            if 24 <= i <= 29:
                continue  # 36-hour packet blackout

        elif case == "mixed_units_ist":
            # Alternate m_bgl (UTC), ft_bgl (IST), cm_bgl (IST) representing same ~11.4m depth
            if i % 3 == 1:
                unit = "ft_bgl"
                val = val / 0.3048
                tz = "IST"
                ts_str = (ts + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
            elif i % 3 == 2:
                unit = "cm_bgl"
                val = val * 100.0
                tz = "IST"
                ts_str = (ts + timedelta(hours=5, minutes=30)).strftime("%d-%m-%Y %H:%M")

        elif case == "genuine_rapid_depletion":
            if i >= 28:
                step_k = i - 27
                val = 12.8 + 0.42 * step_k
                discharge = 7.2

        elif case == "combined_fault_and_depletion":
            if i == 24:
                val = 12.8 + 10.8  # Isolated spike
            elif i == 28:
                val = -999.0       # Hardware sentinel
            elif i >= 31:
                step_k = i - 30
                val = 12.8 + 0.48 * step_k
                discharge = 7.8

        rows.append(
            _base_row(
                station_id,
                ts_str,
                val,
                discharge=discharge,
                unit=unit,
                tz=tz,
                lat=lat,
                lon=lon,
            )
        )

        # Inject 1 exact duplicate packet in Case 07 right after step 15
        if case == "missing_gaps_dup" and i == 15:
            rows.append(dict(rows[-1]))

    return rows


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Use 2026-10-04..2026-10-15 window where real Nagpur Deccan Basalt peers are stable/flat (d72h ~ -0.05m),
    # and 2026-11-20..2026-12-01 for the unseen Stage Test & regional depletion matching unseen_dwlr.csv.
    oct_start = datetime(2026, 10, 4, 0, 0, tzinfo=timezone.utc)
    nov_start = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)

    cases: list[tuple[str, list[dict]]] = [
        ("01_FALSE_normal_healthy_baseline.csv", _build_series("DEMO-01-NORMAL", "normal", base_depth=10.8, start_dt=oct_start)),
        ("02_FALSE_isolated_spike_and_drop.csv", _build_series("DEMO-02-SPIKE-DROP", "isolated_spike_drop", base_depth=11.6, start_dt=oct_start)),
        ("03_FALSE_sentinel_impossible_unit.csv", _build_series("DEMO-03-SENTINEL-UNIT", "sentinel_impossible_unit", base_depth=11.4, start_dt=oct_start)),
        ("04_FALSE_stuck_flatline_sensor.csv", _build_series("DEMO-04-FLATLINE", "flatline", base_depth=11.4, start_dt=oct_start)),
        ("05_FALSE_calibration_drift.csv", _build_series("DEMO-05-DRIFT", "sensor_drift", base_depth=10.6, start_dt=oct_start)),
        ("06_FALSE_intermittent_instability.csv", _build_series("DEMO-06-INSTABILITY", "intermittent_instability", base_depth=11.5, start_dt=oct_start)),
        ("07_FALSE_missing_gaps_and_duplicate.csv", _build_series("DEMO-07-GAPS-DUP", "missing_gaps_dup", base_depth=11.3, start_dt=oct_start)),
        ("08_FALSE_mixed_units_ist_valid.csv", _build_series("DEMO-08-MIXED-UNITS", "mixed_units_ist", base_depth=11.4, start_dt=oct_start)),
        ("09_TRUE_genuine_rapid_depletion.csv", _build_series("DEMO-09-TRUE-DEPLETION", "genuine_rapid_depletion", base_depth=12.8, start_dt=nov_start)),
        ("10_TRUE_AND_FALSE_combined_stage_test.csv", _build_series("DEMO-10-COMBINED-STAGE", "combined_fault_and_depletion", base_depth=12.8, start_dt=nov_start)),
        (
            "11_TRUE_multi_station_regional_drought.csv",
            _build_series("DEMO-11-REG-01", "genuine_rapid_depletion", seed=2027, base_depth=12.6, lat=21.11, lon=78.98, start_dt=nov_start)
            + _build_series("DEMO-11-REG-02", "genuine_rapid_depletion", seed=2028, base_depth=12.9, lat=21.13, lon=79.02, start_dt=nov_start)
            + _build_series("DEMO-11-REG-03", "genuine_rapid_depletion", seed=2029, base_depth=13.2, lat=21.09, lon=78.95, start_dt=nov_start),
        ),
    ]

    for fname, rows in cases:
        df = pd.DataFrame(rows)
        out_path = OUT_DIR / fname
        df.to_csv(out_path, index=False)
        print(f"Wrote {out_path.name}: {len(df)} rows")


if __name__ == "__main__":
    main()
