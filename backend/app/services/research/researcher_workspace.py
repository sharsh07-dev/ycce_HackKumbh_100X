"""Researcher Scientific Workbench service: raw+QC datasets, hydromet/soil covariates, 10yr seasonal decomposition, holdout actual-vs-predicted backtesting, and scientific exports."""

from __future__ import annotations

import csv
import io
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import torch
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.features.hydro_features import (
    FEATURE_COLUMNS,
    HORIZON_DAYS,
    SEQ_FEATURES,
    build_causal_features_for_station,
    build_sequence_windows,
)
from app.models.domain import (
    ExtractionAssessment,
    HydrometObservation,
    QCEvent,
    RawReading,
    RechargeAssessment,
    Station,
    ValidatedReading,
)
from app.services.forecasting.forecaster import load_model_bundle
from app.services.hydrology.analytics import classify_extraction_stage


def _compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Optional[float]]:
    if len(y_true) == 0:
        return {"mae_m": None, "rmse_m": None, "r2": None, "bias_m": None}
    err = y_pred - y_true
    mae = float(np.mean(np.abs(err)))
    rmse = float(math.sqrt(np.mean(err ** 2)))
    bias = float(np.mean(err))
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-8 else None
    return {
        "mae_m": round(mae, 4),
        "rmse_m": round(rmse, 4),
        "r2": round(r2, 4) if r2 is not None else None,
        "bias_m": round(bias, 4),
    }


def _season_for_month(m: int) -> str:
    if m in (3, 4, 5):
        return "Pre-Monsoon (Mar-May)"
    if m in (6, 7, 8, 9):
        return "Monsoon (Jun-Sep)"
    if m in (10, 11, 12):
        return "Post-Monsoon (Oct-Dec)"
    return "Winter (Jan-Feb)"


def get_research_datasets(
    db: Session,
    station_code: str,
    *,
    qc_status: Optional[str] = None,
    limit: int = 240,
) -> Dict[str, Any]:
    """Return raw/validated DWLR readings, quality flags, hydromet+soil series, and 10yr seasonal decomposition."""
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise ValueError(f"Station {station_code} not found")

    # 1. QC status distribution across all persisted readings for this station
    all_val_statuses = db.execute(
        select(ValidatedReading.qc_status, ValidatedReading.forecast_eligible).where(ValidatedReading.station_id == st.id)
    ).all()
    qc_counts: Dict[str, int] = {"VALID": 0, "SUSPECT": 0, "INVALID": 0, "MISSING": 0, "IMPUTED": 0, "DELAYED": 0}
    eligible_count = 0
    for st_val, elig in all_val_statuses:
        qc_counts[st_val] = qc_counts.get(st_val, 0) + 1
        if elig:
            eligible_count += 1

    # 2. Fetch ValidatedReadings + linked RawReadings + HydrometObservations
    val_q = select(ValidatedReading).where(ValidatedReading.station_id == st.id)
    if qc_status and qc_status.upper() != "ALL":
        val_q = val_q.where(ValidatedReading.qc_status == qc_status.upper())
    val_rows = db.execute(val_q.order_by(ValidatedReading.timestamp.desc()).limit(limit)).scalars().all()

    raw_ids = [v.raw_reading_id for v in val_rows if v.raw_reading_id]
    raw_map: Dict[str, RawReading] = {}
    if raw_ids:
        for rr in db.execute(select(RawReading).where(RawReading.id.in_(raw_ids))).scalars().all():
            raw_map[rr.id] = rr

    hm_rows = db.execute(
        select(HydrometObservation).where(HydrometObservation.station_id == st.id).order_by(HydrometObservation.timestamp.desc()).limit(limit * 2)
    ).scalars().all()
    hm_by_ts = {h.timestamp.isoformat(): h for h in hm_rows}

    joined_readings: List[Dict[str, Any]] = []
    for vr in val_rows:
        rr = raw_map.get(vr.raw_reading_id) if vr.raw_reading_id else None
        hm = hm_by_ts.get(vr.timestamp.isoformat())
        joined_readings.append({
            "id": vr.id,
            "timestamp": vr.timestamp.isoformat(),
            "original_value": rr.raw_value if rr else vr.raw_value_m_bgl,
            "original_unit": rr.raw_unit if rr else "m_bgl",
            "source": rr.source if rr else "unknown",
            "raw_value_m_bgl": vr.raw_value_m_bgl,
            "validated_value_m_bgl": vr.validated_value_m_bgl,
            "qc_status": vr.qc_status,
            "fault_type": vr.fault_type,
            "sensor_fault_score": round(vr.sensor_fault_score, 3),
            "depletion_score": round(vr.depletion_score, 3),
            "forecast_eligible": vr.forecast_eligible,
            "detection_method": vr.detection_method,
            "rule_version": vr.rule_version,
            "reason": vr.reason,
            "discharge_lps": vr.discharge_lps,
            "rainfall_mm": round(hm.rainfall_mm, 2) if hm else None,
            "temperature_c": round(hm.temperature_c, 2) if hm else (round(rr.temperature_c, 2) if rr and rr.temperature_c is not None else None),
            "evapotranspiration_mm": round(hm.evapotranspiration_mm, 3) if hm else None,
        })

    # 3. Chronological hydromet + validated depth chart series (recent window)
    hm_chron = list(reversed(hm_rows[: min(len(hm_rows), limit)]))
    val_by_ts = {v.timestamp.isoformat(): v for v in val_rows}
    hydromet_series: List[Dict[str, Any]] = []
    rains: List[float] = []
    temps: List[float] = []
    ets: List[float] = []
    for hm in hm_chron:
        ts_iso = hm.timestamp.isoformat()
        vr = val_by_ts.get(ts_iso)
        rain_v = float(hm.rainfall_mm or 0.0)
        temp_v = float(hm.temperature_c) if hm.temperature_c is not None else None
        et_v = float(hm.evapotranspiration_mm) if hm.evapotranspiration_mm is not None else None
        rains.append(rain_v)
        if temp_v is not None:
            temps.append(temp_v)
        if et_v is not None:
            ets.append(et_v)
        hydromet_series.append({
            "timestamp": ts_iso,
            "date": ts_iso[:16].replace("T", " "),
            "rainfall_mm": round(rain_v, 2),
            "temperature_c": round(temp_v, 2) if temp_v is not None else None,
            "evapotranspiration_mm": round(et_v, 3) if et_v is not None else None,
            "net_p_minus_et_mm": round(rain_v - (et_v or 0.0), 3),
            "validated_depth_m": vr.validated_value_m_bgl if vr else None,
            "discharge_lps": vr.discharge_lps if vr else None,
        })

    hydromet_stats = {
        "observations_count": len(hm_chron),
        "rainfall_total_mm": round(sum(rains), 1),
        "temp_mean_c": round(float(np.mean(temps)), 2) if temps else None,
        "temp_max_c": round(float(np.max(temps)), 2) if temps else None,
        "temp_min_c": round(float(np.min(temps)), 2) if temps else None,
        "et_total_mm": round(sum(ets), 1) if ets else None,
        "et_mean_mm": round(float(np.mean(ets)), 2) if ets else None,
    }

    # 4. Persisted hydrology (read-only lookup of latest RechargeAssessment & ExtractionAssessment)
    lrech = db.execute(
        select(RechargeAssessment).where(RechargeAssessment.station_id == st.id).order_by(RechargeAssessment.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    lext = db.execute(
        select(ExtractionAssessment).where(ExtractionAssessment.station_id == st.id).order_by(ExtractionAssessment.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    au = st.assessment_unit
    stage_pct = lext.stage_of_extraction_pct if lext else (au.stage_of_extraction_pct if au else None)

    hydro_summary = {
        "measured_water_table_rise_m": lrech.measured_water_table_rise_m if lrech else None,
        "estimated_wtf_recharge_mm": lrech.estimated_wtf_recharge_mm if lrech else None,
        "modelled_recharge_mm": lrech.modelled_recharge_mm if lrech else None,
        "daily_recharge_index": lrech.daily_recharge_index if lrech else None,
        "rainfall_total_mm": lrech.rainfall_total_mm if lrech else None,
        "rainfall_correlation_r": lrech.rainfall_correlation_r if lrech else None,
        "rainfall_lag_days": lrech.rainfall_lag_days if lrech else None,
        "water_table_slope_m_per_day": lrech.water_table_slope_m_per_day if lrech else None,
        "stage_of_extraction_pct": stage_pct,
        "extraction_category": lext.extraction_category if lext else (au.official_category if au else classify_extraction_stage(stage_pct)),
        "extraction_data_status": lext.data_status if lext else ("OFFICIAL" if (au and au.stage_of_extraction_pct is not None) else "UNKNOWN"),
        "annual_extractable_resource_mcm": au.annual_extractable_resource_mcm if au else None,
        "annual_extraction_mcm": au.annual_extraction_mcm if au else None,
        "source_reference": au.source_name if au else (lext.source_reference if lext else "Unavailable"),
    }

    # 5. 10-year historical & seasonal decomposition from CSV archive (if present for this station)
    settings = get_settings()
    daily_csv = settings.DATA_DIR / "processed" / "nagpur_10yr_daily.csv"
    ten_yr_monthly: List[Dict[str, Any]] = []
    seasonal_yearly: List[Dict[str, Any]] = []
    ten_yr_available = False

    if daily_csv.exists():
        df_all = pd.read_csv(daily_csv)
        st_df = df_all[df_all["station_id"] == st.station_code].copy()
        if not st_df.empty:
            ten_yr_available = True
            st_df["dt"] = pd.to_datetime(st_df["date"])
            st_df["year"] = st_df["dt"].dt.year
            st_df["month_num"] = st_df["dt"].dt.month
            st_df["ym"] = st_df["dt"].dt.strftime("%Y-%m")

            m_grp = st_df.groupby("ym", as_index=False).agg(
                mean_depth_m=("water_level_depth_m", "mean"),
                min_depth_m=("water_level_depth_m", "min"),
                max_depth_m=("water_level_depth_m", "max"),
                rainfall_mm=("rainfall_mm", "sum"),
                temp_mean_c=("temperature_c", "mean"),
                et_total_mm=("evapotranspiration_mm", "sum"),
            )
            for _, row in m_grp.iterrows():
                ten_yr_monthly.append({
                    "month": row["ym"],
                    "mean_depth_m": round(float(row["mean_depth_m"]), 3),
                    "min_depth_m": round(float(row["min_depth_m"]), 3),
                    "max_depth_m": round(float(row["max_depth_m"]), 3),
                    "rainfall_mm": round(float(row["rainfall_mm"]), 1),
                    "temp_mean_c": round(float(row["temp_mean_c"]), 2),
                    "et_total_mm": round(float(row["et_total_mm"]), 1),
                })

            st_df["season"] = st_df["month_num"].map(_season_for_month)
            for yr, ygrp in st_df.groupby("year"):
                pre = ygrp[ygrp["month_num"].isin([3, 4, 5])]["water_level_depth_m"]
                mon = ygrp[ygrp["month_num"].isin([6, 7, 8, 9])]["water_level_depth_m"]
                post = ygrp[ygrp["month_num"].isin([10, 11, 12])]["water_level_depth_m"]
                win = ygrp[ygrp["month_num"].isin([1, 2])]["water_level_depth_m"]
                pre_v = round(float(pre.mean()), 2) if len(pre) else None
                post_v = round(float(post.mean()), 2) if len(post) else None
                seasonal_yearly.append({
                    "year": int(yr),
                    "winter_m": round(float(win.mean()), 2) if len(win) else None,
                    "pre_monsoon_m": pre_v,
                    "monsoon_m": round(float(mon.mean()), 2) if len(mon) else None,
                    "post_monsoon_m": post_v,
                    "fluctuation_m": round(pre_v - post_v, 2) if (pre_v is not None and post_v is not None) else None,
                    "annual_rainfall_mm": round(float(ygrp["rainfall_mm"].sum()), 1),
                    "mean_et_mm_day": round(float(ygrp["evapotranspiration_mm"].mean()), 2),
                })

    # 6. Recent QC anomaly events summary
    qc_events = db.execute(
        select(QCEvent).where(QCEvent.station_id == st.id).order_by(QCEvent.timestamp.desc()).limit(50)
    ).scalars().all()

    return {
        "station": {
            "station_code": st.station_code,
            "name": st.name,
            "district": st.district,
            "taluka": st.taluka,
            "aquifer_type": st.aquifer_type,
            "specific_yield": st.specific_yield,
            "soil_type": st.soil_type,
            "land_use": st.land_use,
            "well_depth_m": st.well_depth_m,
            "datum_m": st.datum_m,
        },
        "qc_summary": {
            "total_persisted_readings": len(all_val_statuses),
            "forecast_eligible_count": eligible_count,
            "status_counts": qc_counts,
        },
        "readings_table": joined_readings,
        "hydromet_stats": hydromet_stats,
        "hydromet_series": hydromet_series,
        "hydrology_summary": hydro_summary,
        "ten_year_archive_available": ten_yr_available,
        "ten_year_monthly": ten_yr_monthly,
        "seasonal_yearly": seasonal_yearly,
        "qc_events": [
            {
                "id": e.id,
                "timestamp": e.timestamp.isoformat(),
                "event_category": e.event_category,
                "fault_type": e.fault_type,
                "qc_status": e.qc_status,
                "sensor_fault_score": e.sensor_fault_score,
                "depletion_score": e.depletion_score,
                "explanation": e.explanation,
            }
            for e in qc_events
        ],
    }


def compute_holdout_actual_vs_predicted(station_code: str, horizon: str = "7d") -> Dict[str, Any]:
    """Evaluate XGBoost, Random Forest, PyTorch LSTM & baselines strictly on the chronological holdout slice."""
    if horizon not in HORIZON_DAYS:
        raise ValueError(f"Unsupported horizon '{horizon}'. Must be one of {list(HORIZON_DAYS.keys())}")

    bundle = load_model_bundle()
    h_bundle = bundle.get("horizons", {}).get(horizon)
    if not bundle.get("loaded") or h_bundle is None:
        return {"available": False, "reason": "Trained forecast bundle not loaded."}

    settings = get_settings()
    daily_csv = settings.DATA_DIR / "processed" / "nagpur_10yr_daily.csv"
    if not daily_csv.exists():
        return {"available": False, "reason": "10-year calibrated archive CSV not found."}

    df_all = pd.read_csv(daily_csv)
    st_df = df_all[df_all["station_id"] == station_code].sort_values("date").reset_index(drop=True)
    if st_df.empty:
        return {
            "available": False,
            "station_code": station_code,
            "horizon": horizon,
            "reason": f"Station {station_code} is an unseen live-stream site with no multi-year chronological holdout in the 10-year benchmark.",
            "points": [],
            "station_metrics": {},
        }

    h_days = HORIZON_DAYS[horizon]
    climatology = h_bundle["baselines"]["climatology"]
    feat_df = build_causal_features_for_station(st_df, h_days, climatology, include_target=True)

    train_cutoff = bundle["summary"][horizon]["train_cutoff"]
    dt_series = pd.to_datetime(feat_df["date"])
    cutoff_dt = pd.to_datetime(train_cutoff)

    valid_mask = (
        (dt_series > cutoff_dt)
        & feat_df["target_depth_m"].notna()
        & feat_df[FEATURE_COLUMNS].notna().all(axis=1)
    )
    holdout_indices = np.where(valid_mask.values)[0]
    if len(holdout_indices) == 0:
        return {"available": False, "station_code": station_code, "horizon": horizon, "reason": "No valid holdout rows.", "points": [], "station_metrics": {}}

    sub = feat_df.iloc[holdout_indices].copy()
    X = sub[FEATURE_COLUMNS].values.astype(np.float64)
    base_depth = sub["latest_depth_m"].values.astype(np.float64)
    y_actual = sub["target_depth_m"].values.astype(np.float64)

    # 1. Baselines
    y_persist = base_depth.copy()
    target_months = pd.to_datetime(sub["target_date"]).dt.month.values
    seasonal_map = h_bundle["baselines"]["seasonal_means"]
    y_seasonal = np.array(
        [float(seasonal_map.get((station_code, int(m)), base_depth[i])) for i, m in enumerate(target_months)],
        dtype=np.float64,
    )
    ridge_delta = h_bundle["baselines"]["ridge"].predict(h_bundle["baselines"]["lin_scaler"].transform(X))
    y_linear = base_depth + ridge_delta

    # 2. Random Forest & XGBoost
    rf_delta = h_bundle["rf"]["model"].predict(X) if h_bundle.get("rf") else np.zeros_like(base_depth)
    y_rf = base_depth + rf_delta

    xgb_delta = h_bundle["xgb"]["model"].predict(X)
    y_xgb = base_depth + xgb_delta

    # 3. PyTorch Hybrid LSTM & Hybrid XGB+LSTM
    if h_bundle.get("lstm_net") is not None:
        seq_arr = build_sequence_windows(st_df, holdout_indices, seq_len=30)
        sc = h_bundle["lstm_scalers"]
        n_rows = len(holdout_indices)
        seq_s = sc["seq_scaler"].transform(seq_arr.reshape(-1, len(SEQ_FEATURES))).reshape(n_rows, 30, len(SEQ_FEATURES)).astype(np.float32)
        tab_s = sc["tab_scaler"].transform(X).astype(np.float32)
        with torch.no_grad():
            lstm_delta = h_bundle["lstm_net"](torch.from_numpy(seq_s), torch.from_numpy(tab_s)).numpy().astype(np.float64)
    else:
        lstm_delta = xgb_delta
    y_lstm = base_depth + lstm_delta
    y_hybrid = base_depth + 0.55 * xgb_delta + 0.45 * lstm_delta

    model_arrays = {
        "persistence": y_persist,
        "seasonal_mean": y_seasonal,
        "linear_trend": y_linear,
        "random_forest": y_rf,
        "xgboost": y_xgb,
        "lstm": y_lstm,
        "hybrid_xgb_lstm": y_hybrid,
    }
    station_metrics = {name: _compute_regression_metrics(y_actual, pred) for name, pred in model_arrays.items()}

    # Build aligned backtest time series (strictly chronological by target_date)
    points: List[Dict[str, Any]] = []
    for i in range(len(sub)):
        points.append({
            "origin_date": pd.to_datetime(sub["date"].iloc[i]).strftime("%Y-%m-%d"),
            "target_date": pd.to_datetime(sub["target_date"].iloc[i]).strftime("%Y-%m-%d"),
            "actual_depth_m": round(float(y_actual[i]), 3),
            "persistence_m": round(float(y_persist[i]), 3),
            "seasonal_mean_m": round(float(y_seasonal[i]), 3),
            "linear_trend_m": round(float(y_linear[i]), 3),
            "random_forest_m": round(float(y_rf[i]), 3),
            "xgboost_m": round(float(y_xgb[i]), 3),
            "lstm_m": round(float(y_lstm[i]), 3),
            "hybrid_xgb_lstm_m": round(float(y_hybrid[i]), 3),
            "residual_rf_m": round(float(y_rf[i] - y_actual[i]), 3),
            "residual_xgb_m": round(float(y_xgb[i] - y_actual[i]), 3),
            "residual_lstm_m": round(float(y_lstm[i] - y_actual[i]), 3),
        })

    return {
        "available": True,
        "station_code": station_code,
        "horizon": horizon,
        "horizon_days": h_days,
        "train_cutoff": train_cutoff,
        "test_start": points[0]["target_date"] if points else bundle["summary"][horizon]["test_start"],
        "test_end": points[-1]["target_date"] if points else bundle["summary"][horizon]["test_end"],
        "holdout_samples": len(points),
        "champion_model": bundle["summary"][horizon]["champion_model"],
        "station_metrics": station_metrics,
        "points": points,
    }


def export_research_dataset_csv(
    db: Session,
    station_code: str,
    dataset_kind: str = "validated_hydromet",
    horizon: str = "7d",
) -> Tuple[str, str]:
    """Export scientific research CSV across 5 supported dataset types."""
    kind = dataset_kind.lower().strip()
    buf = io.StringIO()
    w = csv.writer(buf)

    if kind == "model_benchmarks":
        csv_path = get_settings().DATA_DIR / "processed" / "forecast_metrics.csv"
        if not csv_path.exists():
            raise ValueError("forecast_metrics.csv not found")
        return "aquasentinel_model_benchmarks.csv", csv_path.read_text(encoding="utf-8")

    if kind == "actual_vs_predicted":
        bt = compute_holdout_actual_vs_predicted(station_code, horizon=horizon)
        if not bt.get("available"):
            raise ValueError(bt.get("reason", "Holdout backtest unavailable for this station"))
        w.writerow([
            "station_code", "horizon", "train_cutoff", "origin_date", "target_date",
            "actual_depth_m", "random_forest_m", "xgboost_m", "lstm_m", "hybrid_xgb_lstm_m",
            "linear_trend_m", "seasonal_mean_m", "persistence_m",
            "residual_rf_m", "residual_xgb_m", "residual_lstm_m",
        ])
        for p in bt["points"]:
            w.writerow([
                station_code, horizon, bt["train_cutoff"], p["origin_date"], p["target_date"],
                p["actual_depth_m"], p["random_forest_m"], p["xgboost_m"], p["lstm_m"], p["hybrid_xgb_lstm_m"],
                p["linear_trend_m"], p["seasonal_mean_m"], p["persistence_m"],
                p["residual_rf_m"], p["residual_xgb_m"], p["residual_lstm_m"],
            ])
        return f"{station_code}_{horizon}_actual_vs_predicted.csv", buf.getvalue()

    if kind == "historical_10yr_daily":
        csv_path = get_settings().DATA_DIR / "processed" / "nagpur_10yr_daily.csv"
        if not csv_path.exists():
            raise ValueError("nagpur_10yr_daily.csv archive unavailable")
        df = pd.read_csv(csv_path)
        st_df = df[df["station_id"] == station_code]
        if st_df.empty:
            raise ValueError(f"No 10-year archive rows for station {station_code}")
        return f"{station_code}_10yr_daily_hydromet.csv", st_df.to_csv(index=False)

    # validated_hydromet or raw_qc from DB
    ds = get_research_datasets(db, station_code, limit=2000)
    st_meta = ds["station"]
    w.writerow([
        "station_code", "district", "taluka", "aquifer_type", "specific_yield", "soil_type",
        "timestamp", "original_value", "original_unit", "raw_value_m_bgl", "validated_value_m_bgl",
        "qc_status", "fault_type", "sensor_fault_score", "depletion_score", "forecast_eligible",
        "detection_method", "rule_version", "discharge_lps", "rainfall_mm", "temperature_c",
        "evapotranspiration_mm", "source", "reason",
    ])
    for r in ds["readings_table"]:
        w.writerow([
            st_meta["station_code"], st_meta["district"], st_meta["taluka"], st_meta["aquifer_type"],
            st_meta["specific_yield"], st_meta["soil_type"], r["timestamp"], r["original_value"],
            r["original_unit"], r["raw_value_m_bgl"], r["validated_value_m_bgl"], r["qc_status"],
            r["fault_type"], r["sensor_fault_score"], r["depletion_score"], r["forecast_eligible"],
            r["detection_method"], r["rule_version"], r["discharge_lps"], r["rainfall_mm"],
            r["temperature_c"], r["evapotranspiration_mm"], r["source"], r["reason"],
        ])
    suffix = "raw_qc_flags" if kind == "raw_qc" else "validated_hydromet_dataset"
    return f"{station_code}_{suffix}.csv", buf.getvalue()
