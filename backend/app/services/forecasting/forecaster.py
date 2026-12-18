"""Fast multi-horizon forecasting inference service (7d, 1m, 6m) for AquaSentinel AI.

Preloads champion/model artifacts into memory so refreshing all three horizons on unseen
telemetry executes in <100ms, supporting the mandatory 60-second live stage window.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
import torch
import xgboost as xgb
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
from app.ml.training.train_pipeline import AquiferHybridLSTM
from app.models.domain import (
    ForecastPoint,
    ForecastRun,
    HydrometObservation,
    ModelRegistry,
    Station,
    ValidatedReading,
)


@lru_cache(maxsize=1)
def load_model_bundle() -> Dict[str, Any]:
    """Load pre-trained multi-horizon model artifacts and registry summary once."""
    settings = get_settings()
    models_dir = settings.MODELS_DIR
    summary_path = models_dir / "registry_summary.json"
    if not summary_path.exists():
        return {"loaded": False, "horizons": {}}

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    bundle: Dict[str, Any] = {"loaded": True, "summary": summary, "horizons": {}}

    for h_label in ("7d", "1m", "6m"):
        b_path = models_dir / "baselines" / f"baselines_{h_label}.joblib"
        rf_path = models_dir / "random_forest" / f"rf_{h_label}.joblib"
        xgb_path = models_dir / "xgboost" / f"xgb_{h_label}.joblib"
        lstm_path = models_dir / "lstm" / f"lstm_{h_label}.pt"
        lstm_sc_path = models_dir / "lstm" / f"lstm_scalers_{h_label}.joblib"

        if not (b_path.exists() and xgb_path.exists()):
            continue

        baselines = joblib.load(b_path)
        rf_art = joblib.load(rf_path) if rf_path.exists() else None
        xgb_art = joblib.load(xgb_path)
        lstm_net = None
        lstm_scalers = None
        lstm_resid = xgb_art["resid_std"]

        if lstm_path.exists() and lstm_sc_path.exists():
            ckpt = torch.load(lstm_path, map_location="cpu", weights_only=False)
            lstm_net = AquiferHybridLSTM(ckpt["seq_dim"], ckpt["tab_dim"], hidden_dim=48)
            lstm_net.load_state_dict(ckpt["state_dict"])
            lstm_net.eval()
            lstm_scalers = joblib.load(lstm_sc_path)
            lstm_resid = float(ckpt.get("resid_std", xgb_art["resid_std"]))

        h_info = summary.get(h_label, {})
        bundle["horizons"][h_label] = {
            "champion": h_info.get("champion_model", "xgboost"),
            "metrics": h_info.get("models", {}),
            "baselines": baselines,
            "rf": rf_art,
            "xgb": xgb_art,
            "lstm_net": lstm_net,
            "lstm_scalers": lstm_scalers,
            "lstm_resid": lstm_resid,
        }
    return bundle


def sync_model_registry_db(db: Session) -> int:
    """Persist registry_summary.json entries into model_registry table."""
    bundle = load_model_bundle()
    if not bundle.get("loaded"):
        return 0
    summary = bundle["summary"]
    count = 0
    for h_label, h_data in summary.items():
        champ = h_data.get("champion_model")
        for family, m_dict in h_data.get("models", {}).items():
            existing = db.execute(
                select(ModelRegistry).where(
                    ModelRegistry.horizon == h_label,
                    ModelRegistry.model_family == family,
                    ModelRegistry.version == "v1.0.0",
                )
            ).scalar_one_or_none()
            if existing is None:
                db.add(
                    ModelRegistry(
                        model_name=f"{family}_{h_label}",
                        model_family=family,
                        horizon=h_label,
                        version="v1.0.0",
                        artifact_path=f"models/{family}/{family}_{h_label}",
                        is_champion=(family == champ),
                        metrics_json=m_dict,
                        feature_names=FEATURE_COLUMNS,
                    )
                )
                count += 1
    db.flush()
    return count


def _station_daily_dataframe(db: Session, station: Station) -> pd.DataFrame:
    """Aggregate ONLY QC-validated (VALID) readings + hydromet into daily causal frames."""
    val_rows = db.execute(
        select(ValidatedReading)
        .where(
            ValidatedReading.station_id == station.id,
            ValidatedReading.qc_status == "VALID",
            ValidatedReading.forecast_eligible.is_(True),
        )
        .order_by(ValidatedReading.timestamp.asc())
    ).scalars().all()

    if not val_rows:
        return pd.DataFrame()

    hm_rows = db.execute(
        select(HydrometObservation)
        .where(HydrometObservation.station_id == station.id)
        .order_by(HydrometObservation.timestamp.asc())
    ).scalars().all()

    hm_daily: Dict[str, Dict[str, float]] = {}
    for h in hm_rows:
        hts = h.timestamp if h.timestamp.tzinfo else h.timestamp.replace(tzinfo=timezone.utc)
        dkey = hts.strftime("%Y-%m-%d")
        bucket = hm_daily.setdefault(dkey, {"rain": 0.0, "temps": [], "ets": []})
        bucket["rain"] += float(h.rainfall_mm or 0.0)
        bucket["temps"].append(float(h.temperature_c or 28.0))
        bucket["ets"].append(float(h.evapotranspiration_mm or 4.0))

    daily_map: Dict[str, Dict[str, Any]] = {}
    for r in val_rows:
        if r.validated_value_m_bgl is None:
            continue
        rts = r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc)
        dkey = rts.strftime("%Y-%m-%d")
        b = daily_map.setdefault(dkey, {"depths": [], "discharges": [], "count": 0})
        b["depths"].append(float(r.validated_value_m_bgl))
        if r.discharge_lps is not None:
            b["discharges"].append(float(r.discharge_lps))
        b["count"] += 1

    records = []
    for dkey in sorted(daily_map.keys()):
        b = daily_map[dkey]
        hm = hm_daily.get(dkey, {})
        records.append({
            "station_id": station.station_code,
            "date": dkey,
            "water_level_depth_m": float(np.mean(b["depths"])),
            "rainfall_mm": float(hm.get("rain", 0.0)),
            "temperature_c": float(np.mean(hm["temps"])) if hm.get("temps") else 28.0,
            "evapotranspiration_mm": float(np.mean(hm["ets"])) if hm.get("ets") else 4.0,
            "discharge_lps": float(np.mean(b["discharges"])) if b["discharges"] else 2.0,
            "specific_yield": station.specific_yield,
            "qc_completeness_ratio": min(1.0, b["count"] / 4.0),
        })
    return pd.DataFrame(records)


def _predict_single_horizon(
    station: Station,
    daily_df: pd.DataFrame,
    horizon_label: str,
    model_choice: Optional[str] = None,
) -> Dict[str, Any]:
    bundle = load_model_bundle()
    h_days = HORIZON_DAYS[horizon_label]
    latest_date = pd.to_datetime(daily_df["date"].iloc[-1]).to_pydatetime().replace(tzinfo=timezone.utc)
    latest_depth = float(daily_df["water_level_depth_m"].iloc[-1])

    # Determine date span for statistical confidence rating
    first_date = pd.to_datetime(daily_df["date"].iloc[0]).to_pydatetime().replace(tzinfo=timezone.utc)
    span_days = max(1, (latest_date - first_date).days)

    h_bundle = bundle.get("horizons", {}).get(horizon_label)
    can_use_ml = bool(h_bundle and len(daily_df) >= 7)

    attributions: Dict[str, float] = {}
    metrics_dict: Dict[str, Any] = {}
    chosen_model = model_choice or (h_bundle["champion"] if h_bundle else "trend_fallback")

    if can_use_ml:
        # Pad short unseen series (<31 days) cleanly using earliest observed day (causal backward-safe station init)
        # Wait: never pad with future; repeat earliest observed daily row at the start if < 31 days
        work_df = daily_df.copy()
        if len(work_df) < 31:
            pad_n = 31 - len(work_df)
            first_row = work_df.iloc[[0]].copy()
            pad_rows = []
            base_dt = pd.to_datetime(first_row["date"].iloc[0])
            for k in range(pad_n, 0, -1):
                r_copy = first_row.copy()
                r_copy["date"] = (base_dt - pd.Timedelta(days=k)).strftime("%Y-%m-%d")
                pad_rows.append(r_copy)
            work_df = pd.concat(pad_rows + [work_df], ignore_index=True)

        climatology = h_bundle["baselines"]["climatology"]
        feat_df = build_causal_features_for_station(work_df, h_days, climatology, include_target=False)
        X_last = feat_df[FEATURE_COLUMNS].iloc[[-1]].values.astype(np.float64)

        xgb_model = h_bundle["xgb"]["model"]
        xgb_delta = float(xgb_model.predict(X_last)[0])
        xgb_resid = float(h_bundle["xgb"]["resid_std"])

        # Native TreeSHAP attributions directly from XGBoost C++ engine
        booster = xgb_model.get_booster()
        contribs = booster.predict(xgb.DMatrix(X_last, feature_names=FEATURE_COLUMNS), pred_contribs=True)[0]
        raw_attr = {FEATURE_COLUMNS[i]: round(float(contribs[i]), 4) for i in range(len(FEATURE_COLUMNS))}
        top_attr = dict(sorted(raw_attr.items(), key=lambda kv: abs(kv[1]), reverse=True)[:8])
        attributions = top_attr

        rf_delta = float(h_bundle["rf"]["model"].predict(X_last)[0]) if h_bundle.get("rf") else xgb_delta
        rf_resid = float(h_bundle["rf"]["resid_std"]) if h_bundle.get("rf") else xgb_resid

        lin_sc = h_bundle["baselines"]["lin_scaler"]
        ridge = h_bundle["baselines"]["ridge"]
        lin_delta = float(ridge.predict(lin_sc.transform(X_last))[0])
        lin_resid = float(h_bundle["baselines"]["lin_resid_std"])

        lstm_delta = xgb_delta
        lstm_resid = xgb_resid
        if h_bundle.get("lstm_net") is not None:
            seq_arr = build_sequence_windows(work_df, np.array([len(work_df) - 1]), seq_len=30, climatology=climatology)
            sc = h_bundle["lstm_scalers"]
            seq_s = sc["seq_scaler"].transform(seq_arr.reshape(-1, len(SEQ_FEATURES))).reshape(1, 30, len(SEQ_FEATURES)).astype(np.float32)
            tab_s = sc["tab_scaler"].transform(X_last).astype(np.float32)
            with torch.no_grad(), torch.backends.mkldnn.flags(enabled=False):
                lstm_delta = float(h_bundle["lstm_net"](torch.from_numpy(seq_s), torch.from_numpy(tab_s)).numpy()[0])
            lstm_resid = float(h_bundle["lstm_resid"])

        pred_map = {
            "persistence": (0.0, float(h_bundle["baselines"]["persist_resid_std"])),
            "seasonal_mean": (
                float(h_bundle["baselines"]["seasonal_means"].get((station.station_code, (latest_date + timedelta(days=h_days)).month), latest_depth) - latest_depth),
                float(h_bundle["baselines"]["persist_resid_std"]),
            ),
            "linear_trend": (lin_delta, lin_resid),
            "random_forest": (rf_delta, rf_resid),
            "xgboost": (xgb_delta, xgb_resid),
            "lstm": (lstm_delta, lstm_resid),
            "hybrid_xgb_lstm": (0.55 * xgb_delta + 0.45 * lstm_delta, 0.5 * (xgb_resid + lstm_resid)),
        }
        if chosen_model not in pred_map:
            chosen_model = "xgboost"
        end_delta, resid_std = pred_map[chosen_model]
        metrics_dict = h_bundle["metrics"].get(chosen_model, {})
    else:
        # Short-history (<7 days) unseen stream fallback: local OLS slope damped over horizon
        chosen_model = "damped_local_trend_fallback"
        depths = daily_df["water_level_depth_m"].values
        x = np.arange(len(depths), dtype=np.float64)
        slope = float(np.polyfit(x, depths, 1)[0]) if len(depths) >= 2 else 0.0
        # Damp slope smoothly over long horizons so short 3-day spikes don't linearly shoot to infinity
        effective_days = min(h_days, 14.0 + 0.25 * max(0, h_days - 14))
        end_delta = float(np.clip(slope * effective_days, -6.0, 10.0))
        resid_std = max(0.35, 0.15 * math.sqrt(h_days))
        attributions = {"recent_local_slope_m_per_day": round(slope, 4)}

    end_depth = max(0.5, min(station.well_depth_m, latest_depth + end_delta))

    # Build smooth multi-step trajectory points from t+1 to t+h_days
    if horizon_label == "7d":
        step_days = list(range(1, 8))
    elif horizon_label == "1m":
        step_days = [1, 3, 5, 7, 10, 14, 18, 22, 26, 30]
    else:
        step_days = [7, 14, 30, 45, 60, 75, 90, 105, 120, 135, 150, 165, 180]

    # Current stage reference (official CGWB assessment unit when linked, else threshold-scaled hydrogeological estimate)
    if station.assessment_unit and station.assessment_unit.stage_of_extraction_pct is not None:
        base_stage = float(station.assessment_unit.stage_of_extraction_pct)
    else:
        span_m = max(1.0, float(station.emergency_threshold_m) - float(station.watch_threshold_m))
        rel = max(0.0, min(1.3, (latest_depth - float(station.watch_threshold_m)) / span_m))
        base_stage = round(55.0 + 55.0 * rel, 1)

    points: List[Dict[str, Any]] = []
    for idx, sd in enumerate(step_days, start=1):
        frac = sd / float(h_days)
        # Concave growth of uncertainty and monotonic interpolation of predicted delta
        pt_depth = max(0.5, min(station.well_depth_m, latest_depth + end_delta * (frac ** 0.88)))
        hw = 1.645 * max(0.08, resid_std) * math.sqrt(frac)
        low = max(0.2, pt_depth - hw)
        high = min(station.well_depth_m + 5.0, pt_depth + hw)
        pred_stage = None
        if base_stage is not None:
            # Stage proxy adjustment proportional to change in depth vs threshold margin
            pred_stage = round(max(15.0, min(180.0, base_stage + (pt_depth - latest_depth) * 2.2)), 1)
        points.append({
            "step_index": idx,
            "target_timestamp": latest_date + timedelta(days=sd),
            "predicted_depth_m": round(pt_depth, 3),
            "lower_bound_m": round(low, 3),
            "upper_bound_m": round(high, 3),
            "predicted_stage_pct": pred_stage,
        })

    if span_days >= 180 and len(daily_df) >= 60:
        conf_label = "high"
    elif span_days >= 14 and len(daily_df) >= 7:
        conf_label = "moderate"
    else:
        conf_label = "low"

    return {
        "horizon": horizon_label,
        "horizon_days": h_days,
        "model_name": chosen_model,
        "model_version": "v1.0.0",
        "input_cutoff": latest_date,
        "latest_valid_observation_m": round(latest_depth, 3),
        "predicted_end_depth_m": round(end_depth, 3),
        "predicted_stage_pct": points[-1]["predicted_stage_pct"] if points else base_stage,
        "confidence_label": conf_label,
        "weather_assumption": "Climatological monthly rainfall/ET/temperature baseline fitted strictly on training split (zero future weather leakage).",
        "metrics": metrics_dict,
        "feature_attributions": attributions,
        "points": points,
    }


def refresh_station_forecasts(
    db: Session,
    station: Station,
    *,
    model_choice: Optional[str] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """Refresh 7d, 1m, and 6m forecasts for a station strictly from QC-validated observations."""
    daily_df = _station_daily_dataframe(db, station)
    if daily_df.empty:
        return {
            "station_code": station.station_code,
            "status": "NO_VALID_DATA",
            "horizons": {},
        }

    horizons_out: Dict[str, Any] = {}
    for h_label in ("7d", "1m", "6m"):
        res = _predict_single_horizon(station, daily_df, h_label, model_choice=model_choice)
        if persist:
            run = ForecastRun(
                station_id=station.id,
                horizon=h_label,
                model_name=res["model_name"],
                model_version=res["model_version"],
                input_cutoff=res["input_cutoff"],
                latest_valid_observation_m=res["latest_valid_observation_m"],
                predicted_end_depth_m=res["predicted_end_depth_m"],
                predicted_stage_pct=res["predicted_stage_pct"],
                confidence_label=res["confidence_label"],
                weather_assumption=res["weather_assumption"],
                metrics_json=res["metrics"],
                feature_attributions=res["feature_attributions"],
            )
            db.add(run)
            db.flush()
            for pt in res["points"]:
                db.add(
                    ForecastPoint(
                        forecast_run_id=run.id,
                        step_index=pt["step_index"],
                        target_timestamp=pt["target_timestamp"],
                        predicted_depth_m=pt["predicted_depth_m"],
                        lower_bound_m=pt["lower_bound_m"],
                        upper_bound_m=pt["upper_bound_m"],
                        predicted_stage_pct=pt["predicted_stage_pct"],
                    )
                )
        res_serialized = dict(res)
        res_serialized["input_cutoff"] = res["input_cutoff"].isoformat()
        res_serialized["points"] = [
            {**p, "target_timestamp": p["target_timestamp"].isoformat()} for p in res["points"]
        ]
        horizons_out[h_label] = res_serialized

    if persist:
        db.flush()

    return {
        "station_code": station.station_code,
        "status": "OK",
        "valid_days_used": len(daily_df),
        "horizons": horizons_out,
    }
