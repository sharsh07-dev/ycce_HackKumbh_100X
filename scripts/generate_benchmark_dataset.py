"""Generate 10-year (2016-2026) 6-hourly Nagpur & Vidarbha calibrated benchmark telemetry and hydromet dataset.

NOTE ON PROVENANCE:
This script generates a clearly labelled HYDROGEOLOGICALLY CALIBRATED SYNTHETIC BENCHMARK
for Nagpur & Vidarbha (Deccan Basalt, Kanhan-Pench Alluvium, Gondwana Sandstone) at 4 readings/day
(6-hourly cadence) over 10 years, incorporating IMD-like SW monsoon seasonality, ERA5-like summer
temperature/ET cycles, and realistic aquifer specific yields (Sy). It is NOT raw CGWB telemetry.
"""

from __future__ import annotations

import csv
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.seed import STATIONS_SEED


def generate_10yr_dataset(
    output_6h_path: Path,
    output_daily_path: Path,
    *,
    years: int = 10,
    seed: int = 2026,
) -> tuple[Path, Path]:
    rng = np.random.default_rng(seed)
    end_dt = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)
    total_steps = years * 365 * 4  # 4 readings/day at 6-hourly cadence
    start_dt = end_dt - timedelta(hours=6 * (total_steps - 1))

    # Build shared regional Nagpur/Vidarbha daily monsoon weather over 10 years
    total_days = years * 365 + 2
    daily_dates = [start_dt.date() + timedelta(days=d) for d in range(total_days)]
    # Inter-annual monsoon factor (e.g., deficit years 2018, 2023, 2026)
    annual_monsoon_mult = {
        2016: 1.05, 2017: 0.96, 2018: 0.72, 2019: 1.15, 2020: 1.08,
        2021: 1.02, 2022: 1.12, 2023: 0.78, 2024: 0.88, 2025: 0.84, 2026: 0.74,
    }

    regional_rain = np.zeros(total_days)
    regional_temp = np.zeros(total_days)
    regional_et = np.zeros(total_days)

    for d_idx, dt in enumerate(daily_dates):
        doy = dt.timetuple().tm_yday
        # Nagpur climate: SW monsoon June-Sep (DOY 160-275), hot summer Apr-May (41-44 C), cool Dec-Jan (21-24 C)
        temp_base = 28.5 + 9.5 * math.sin(2 * math.pi * (doy - 65) / 365.0)
        # Monsoon cooling dip
        if 170 <= doy <= 265:
            temp_base -= 4.5
        temp = float(np.clip(temp_base + rng.normal(0, 1.4), 14.0, 46.0))
        et = float(np.clip(2.2 + 0.14 * max(0.0, temp - 18.0) - (0.8 if 170 <= doy <= 265 else 0.0) + rng.normal(0, 0.3), 1.5, 9.5))

        mult = annual_monsoon_mult.get(dt.year, 1.0)
        if 160 <= doy <= 275:
            p_wet = 0.42 * mult
            rain = float(rng.gamma(1.6, 15.0) * mult) if rng.random() < p_wet else 0.0
        elif 276 <= doy <= 315:
            rain = float(rng.gamma(1.1, 6.0)) if rng.random() < 0.12 else 0.0
        else:
            rain = float(rng.gamma(0.9, 4.0)) if rng.random() < 0.04 else 0.0

        regional_rain[d_idx] = round(rain, 2)
        regional_temp[d_idx] = round(temp, 2)
        regional_et[d_idx] = round(et, 2)

    output_6h_path.parent.mkdir(parents=True, exist_ok=True)
    output_daily_path.parent.mkdir(parents=True, exist_ok=True)

    daily_records = []
    with output_6h_path.open("w", newline="", encoding="utf-8") as f6h:
        writer = csv.writer(f6h)
        writer.writerow([
            "station_id", "timestamp", "water_level_depth_m", "discharge_lps",
            "rainfall_mm", "temperature_c", "evapotranspiration_mm",
            "battery_voltage", "signal_csq", "aquifer_type", "specific_yield", "source",
        ])

        for st_idx, st in enumerate(STATIONS_SEED):
            st_code = st[0]
            aq_code = st[10]
            warn_th = st[14]
            is_alluv = "ALLUV" in aq_code
            sy = 0.095 if is_alluv else (0.045 if "GONDWANA" in aq_code else 0.020)
            # Stress / extraction pressure per station
            stress = 0.85 if st_code in {"NGP-NAG-01", "NGP-NAG-02", "NGP-KTL-01", "VRD-AMR-01"} else (0.62 if st_code in {"NGP-HNG-01", "NGP-HNG-02", "VRD-WRD-01"} else 0.42)
            base_depth = warn_th - 4.2

            depth = base_depth
            rain_mem_7 = 0.0
            rain_mem_30 = 0.0
            step_dt = start_dt
            daily_sum_wl = 0.0
            daily_cnt = 0
            cur_day = start_dt.date()

            for step in range(total_steps):
                d_idx = (step_dt.date() - start_dt.date()).days
                d_rain = max(0.0, regional_rain[d_idx] * (0.85 + 0.3 * rng.random()))
                d_temp = regional_temp[d_idx] + rng.normal(0, 0.3)
                d_et = regional_et[d_idx]

                # Update 6-hourly rain split & lagged recharge memory
                step_rain = round(d_rain / 4.0, 2)
                rain_mem_7 = 0.86 * rain_mem_7 + step_rain
                rain_mem_30 = 0.967 * rain_mem_30 + step_rain

                # Hydrogeological water-balance step (m_bgl: + = deeper, - = recharge rise)
                # Extraction higher in dry months (Nov-May) and stressed basins
                month = step_dt.month
                dry_season_pump = 1.35 if month in (2, 3, 4, 5) else (0.45 if month in (7, 8, 9) else 0.95)
                secular_drift = (0.00045 if stress > 0.75 else (0.00018 if stress > 0.55 else 0.00004))
                pumping_drawdown = (0.0045 + 0.0085 * stress) * dry_season_pump * (0.02 / max(0.015, sy)) ** 0.25
                et_loss = 0.0007 * max(0.0, d_et - 2.0)
                # Lagged recharge rise from rain memory (Sy controls magnitude of rise per mm!)
                recharge_rise = (rain_mem_7 * 0.0008 + rain_mem_30 * 0.00025) / max(0.018, sy ** 0.35)
                # Head-dependent natural discharge relaxation toward equilibrium
                relax = 0.0012 * (depth - base_depth)

                diurnal_baro = 0.03 * math.sin(2 * math.pi * step_dt.hour / 24.0)
                depth = max(1.2, depth + secular_drift + pumping_drawdown + et_loss - recharge_rise - relax + rng.normal(0, 0.015))
                obs_depth = round(depth + diurnal_baro, 3)

                discharge_lps = round(max(0.0, (1.5 + 4.5 * stress * dry_season_pump) + rng.normal(0, 0.4)), 2)
                batt = round(3.62 - 0.08 * ((step % 4000) / 4000.0) + rng.normal(0, 0.01), 2)
                csq = int(np.clip(18 + rng.normal(0, 2), 6, 30))

                writer.writerow([
                    st_code, step_dt.isoformat().replace("+00:00", "Z"), obs_depth, discharge_lps,
                    step_rain, round(d_temp, 2), round(d_et / 4.0, 3), batt, csq,
                    "Alluvium" if is_alluv else ("Sandstone / Basalt" if "GONDWANA" in aq_code else "Deccan Basalt"),
                    sy, "nagpur_10yr_calibrated_benchmark",
                ])

                if step_dt.date() != cur_day:
                    daily_records.append({
                        "station_id": st_code,
                        "date": cur_day.isoformat(),
                        "water_level_depth_m": round(daily_sum_wl / max(1, daily_cnt), 3),
                        "discharge_lps": discharge_lps,
                        "rainfall_mm": regional_rain[max(0, d_idx - 1)],
                        "temperature_c": regional_temp[max(0, d_idx - 1)],
                        "evapotranspiration_mm": regional_et[max(0, d_idx - 1)],
                        "specific_yield": sy,
                        "aquifer_type": "Alluvium" if is_alluv else ("Sandstone / Basalt" if "GONDWANA" in aq_code else "Deccan Basalt"),
                    })
                    cur_day = step_dt.date()
                    daily_sum_wl = 0.0
                    daily_cnt = 0

                daily_sum_wl += obs_depth
                daily_cnt += 1
                step_dt += timedelta(hours=6)

            if daily_cnt > 0:
                daily_records.append({
                    "station_id": st_code,
                    "date": cur_day.isoformat(),
                    "water_level_depth_m": round(daily_sum_wl / daily_cnt, 3),
                    "discharge_lps": discharge_lps,
                    "rainfall_mm": regional_rain[-1],
                    "temperature_c": regional_temp[-1],
                    "evapotranspiration_mm": regional_et[-1],
                    "specific_yield": sy,
                    "aquifer_type": "Alluvium" if is_alluv else ("Sandstone / Basalt" if "GONDWANA" in aq_code else "Deccan Basalt"),
                })

    pd.DataFrame(daily_records).to_csv(output_daily_path, index=False)
    print(f"Generated 6-hourly 10yr benchmark: {output_6h_path} ({total_steps * len(STATIONS_SEED)} rows)")
    print(f"Generated daily 10yr benchmark:    {output_daily_path} ({len(daily_records)} rows)")
    return output_6h_path, output_daily_path


if __name__ == "__main__":
    generate_10yr_dataset(
        PROJECT_ROOT / "data" / "processed" / "nagpur_10yr_6hourly.csv",
        PROJECT_ROOT / "data" / "processed" / "nagpur_10yr_daily.csv",
    )
