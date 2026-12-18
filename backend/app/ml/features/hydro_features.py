"""Strictly causal feature engineering for 7-day, 1-month (30d), and 6-month (180d) GWL forecasting.

ZERO FUTURE LEAKAGE GUARANTEE:
- All lags, rolling means, slopes, and weather sums at time `t` use ONLY `<= t`.
- Target is `delta_depth = depth(t + H) - depth(t)` so models generalize across unseen station depths.
- Future weather covariates are NEVER read from `t+1..t+H`; instead, historical monthly climatology
  fitted strictly on training data is used for target horizon seasonality.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

HORIZON_DAYS: Dict[str, int] = {
    "7d": 7,
    "1m": 30,
    "6m": 180,
}

FEATURE_COLUMNS: List[str] = [
    "latest_depth_m",
    "delta_1d",
    "delta_3d",
    "delta_7d",
    "delta_14d",
    "delta_30d",
    "slope_7d",
    "slope_30d",
    "rolling_std_7d",
    "rolling_std_30d",
    "rain_1d",
    "rain_7d",
    "rain_30d",
    "rain_90d",
    "et_7d",
    "et_30d",
    "temp_7d",
    "water_balance_30d",
    "clim_target_rain_mm",
    "clim_target_et_mm",
    "clim_curr_depth_m",
    "clim_target_delta_m",
    "depth_vs_clim_anom_m",
    "rain_anom_30d_mm",
    "sin_doy",
    "cos_doy",
    "target_sin_doy",
    "target_cos_doy",
    "specific_yield",
    "discharge_lps",
    "qc_completeness_ratio",
]

SEQ_FEATURES: List[str] = [
    "step_delta_1d",
    "depth_anom_m",
    "rainfall_mm",
    "temperature_c",
    "evapotranspiration_mm",
    "sin_doy",
    "cos_doy",
]


def compute_monthly_climatology(train_df: pd.DataFrame) -> Dict[int, Dict[str, float]]:
    """Compute monthly rain/ET/temp/depth climatology strictly on training slice."""
    df = train_df.copy()
    df["month"] = pd.to_datetime(df["date"]).dt.month
    clim: Dict[int, Dict[str, float]] = {}
    overall_depth = float(df["water_level_depth_m"].mean()) if len(df) else 10.0
    for m in range(1, 13):
        sub = df[df["month"] == m]
        if len(sub):
            clim[m] = {
                "rain_mm": float(sub["rainfall_mm"].mean()),
                "et_mm": float(sub["evapotranspiration_mm"].mean()),
                "temp_c": float(sub["temperature_c"].mean()),
                "depth_m": float(sub["water_level_depth_m"].mean()),
            }
        else:
            clim[m] = {"rain_mm": 2.5, "et_mm": 4.2, "temp_c": 28.0, "depth_m": overall_depth}
    return clim


def build_causal_features_for_station(
    st_df: pd.DataFrame,
    horizon_days: int,
    climatology: Dict[int, Dict[str, float]],
    *,
    include_target: bool = True,
) -> pd.DataFrame:
    """Construct causal feature table for one station at a fixed forecast horizon."""
    df = st_df.sort_values("date").reset_index(drop=True).copy()
    df["date"] = pd.to_datetime(df["date"])
    if "qc_completeness_ratio" not in df.columns:
        df["qc_completeness_ratio"] = 1.0
    if "specific_yield" not in df.columns:
        df["specific_yield"] = 0.02
    if "discharge_lps" not in df.columns:
        df["discharge_lps"] = 2.0

    wl = df["water_level_depth_m"].astype(float)
    rain = df["rainfall_mm"].fillna(0.0).astype(float)
    et = df["evapotranspiration_mm"].fillna(4.0).astype(float)
    temp = df["temperature_c"].fillna(28.0).astype(float)

    df["latest_depth_m"] = wl
    df["delta_1d"] = wl - wl.shift(1)
    df["delta_3d"] = wl - wl.shift(3)
    df["delta_7d"] = wl - wl.shift(7)
    df["delta_14d"] = wl - wl.shift(14)
    df["delta_30d"] = wl - wl.shift(30)

    df["slope_7d"] = df["delta_7d"] / 7.0
    df["slope_30d"] = df["delta_30d"] / 30.0
    df["rolling_std_7d"] = wl.rolling(7, min_periods=2).std().fillna(0.02)
    df["rolling_std_30d"] = wl.rolling(30, min_periods=4).std().fillna(0.05)

    df["rain_1d"] = rain
    df["rain_7d"] = rain.rolling(7, min_periods=1).sum()
    df["rain_30d"] = rain.rolling(30, min_periods=1).sum()
    df["rain_90d"] = rain.rolling(90, min_periods=1).sum()
    df["et_7d"] = et.rolling(7, min_periods=1).sum()
    df["et_30d"] = et.rolling(30, min_periods=1).sum()
    df["temp_7d"] = temp.rolling(7, min_periods=1).mean()
    df["water_balance_30d"] = df["rain_30d"] - df["et_30d"] * 2.5

    doy = df["date"].dt.dayofyear.astype(float)
    df["sin_doy"] = np.sin(2.0 * math.pi * doy / 365.25)
    df["cos_doy"] = np.cos(2.0 * math.pi * doy / 365.25)

    target_dates = df["date"] + pd.to_timedelta(horizon_days, unit="D")
    t_doy = target_dates.dt.dayofyear.astype(float)
    c_month = df["date"].dt.month
    t_month = target_dates.dt.month
    df["target_sin_doy"] = np.sin(2.0 * math.pi * t_doy / 365.25)
    df["target_cos_doy"] = np.cos(2.0 * math.pi * t_doy / 365.25)

    # Climatology priors at current & target month (from causal training set only — zero future leakage!)
    df["clim_target_rain_mm"] = t_month.map(lambda m: climatology.get(int(m), {}).get("rain_mm", 2.5))
    df["clim_target_et_mm"] = t_month.map(lambda m: climatology.get(int(m), {}).get("et_mm", 4.0))
    df["clim_curr_depth_m"] = c_month.map(lambda m: climatology.get(int(m), {}).get("depth_m", 10.0))
    clim_tgt_depth = t_month.map(lambda m: climatology.get(int(m), {}).get("depth_m", 10.0))
    df["clim_target_delta_m"] = clim_tgt_depth - df["clim_curr_depth_m"]
    df["depth_vs_clim_anom_m"] = df["latest_depth_m"] - df["clim_curr_depth_m"]
    clim_curr_rain_30 = c_month.map(lambda m: climatology.get(int(m), {}).get("rain_mm", 2.5) * 30.0)
    df["rain_anom_30d_mm"] = df["rain_30d"] - clim_curr_rain_30

    if include_target:
        df["target_date"] = target_dates
        df["target_depth_m"] = wl.shift(-horizon_days)
        df["target_delta_m"] = df["target_depth_m"] - wl

    return df


def build_sequence_windows(
    st_df: pd.DataFrame,
    indices: np.ndarray,
    *,
    seq_len: int = 30,
    climatology: Optional[Dict[int, Dict[str, float]]] = None,
) -> np.ndarray:
    """Build causal (N, seq_len, len(SEQ_FEATURES)) sequences strictly ending at each index i."""
    df = st_df.sort_values("date").reset_index(drop=True).copy()
    df["date"] = pd.to_datetime(df["date"])
    doy = df["date"].dt.dayofyear.astype(float)
    wl = df["water_level_depth_m"].astype(float)
    step_delta = wl.diff().fillna(0.0).values
    if climatology:
        clim_d = df["date"].dt.month.map(lambda m: climatology.get(int(m), {}).get("depth_m", float(wl.mean()))).values
        depth_anom = (wl.values - clim_d).astype(np.float64)
    else:
        depth_anom = (wl.values - wl.expanding(min_periods=1).mean().values).astype(np.float64)
    rain = df["rainfall_mm"].fillna(0.0).astype(float).values
    temp = df["temperature_c"].fillna(28.0).astype(float).values
    et = df["evapotranspiration_mm"].fillna(4.0).astype(float).values
    sin_d = np.sin(2.0 * math.pi * doy / 365.25).values
    cos_d = np.cos(2.0 * math.pi * doy / 365.25).values

    mat = np.column_stack([step_delta, depth_anom, rain, temp, et, sin_d, cos_d]).astype(np.float32)
    seqs = np.zeros((len(indices), seq_len, mat.shape[1]), dtype=np.float32)
    for out_k, idx in enumerate(indices):
        start = max(0, int(idx) - seq_len + 1)
        window = mat[start : int(idx) + 1]
        seqs[out_k, -len(window) :, :] = window
    return seqs
