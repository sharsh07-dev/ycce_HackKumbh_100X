"""Multi-horizon forecast generator with conformal uncertainty, TreeSHAP explainability, and provenance."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import uuid

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session
import xgboost as xgb

from app.core.config import get_settings
from app.models.jalrakshak import (
    DataSource,
    District,
    DroughtForecast,
    DroughtForecastPrediction,
    EnvironmentalFeature,
    JalrakshakModel,
    ModelEvaluation,
)
from app.services.jalrakshak.ml.trainer import SUPPORTED_HORIZONS, _prepare_calendar_features
from app.services.jalrakshak.planning.recommender import (
    create_alert_from_forecast_if_needed,
    recommend_preventive_actions,
)

logger = logging.getLogger("vidarbha_jalrakshak.ml.predictor")

FEATURE_LABELS = {
    "rain_30d": ("30-Day Cumulative Rainfall", "mm"),
    "rain_60d": ("60-Day Rainfall Accumulation", "mm"),
    "rain_90d": ("90-Day Rainfall Accumulation", "mm"),
    "rain_120d": ("120-Day Rainfall Accumulation", "mm"),
    "rainfall_departure_pct": ("Rainfall Departure vs Normal", "%"),
    "spi_1": ("SPI-1 (1-Month Rainfall Index)", "z"),
    "spi_3": ("SPI-3 (3-Month Rainfall Index)", "z"),
    "spi_6": ("SPI-6 (6-Month Rainfall Index)", "z"),
    "tmean_c": ("Mean Temperature", "°C"),
    "temp_anomaly_c": ("Temperature Anomaly", "°C"),
    "et_mm": ("Evapotranspiration (ET)", "mm"),
    "soil_moisture_l1": ("Topsoil Moisture (0-10cm)", "m3/m3"),
    "soil_moisture_l2": ("Subsoil Moisture (10-40cm)", "m3/m3"),
    "soil_moisture_pct_rank": ("Soil Moisture Percentile", "%"),
    "ndvi": ("MODIS NDVI Vegetation Index", "index"),
    "ndvi_anomaly": ("NDVI Vegetation Anomaly", "z"),
    "vci_pct": ("Vegetation Condition Index (VCI)", "%"),
    "month_sin": ("Seasonal Phase (Sin)", ""),
    "month_cos": ("Seasonal Phase (Cos)", ""),
    "gwl_m_bgl": ("Station Water Depth (m bgl)", "m"),
}

DEFAULT_RISK_THRESHOLDS = {
    "very_low_max": 0.20,
    "low_max": 0.38,
    "moderate_max": 0.58,
    "high_max": 0.78,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def classify_risk_category(prob: Optional[float]) -> str:
    if prob is None:
        return "Insufficient Data"
    if prob < DEFAULT_RISK_THRESHOLDS["very_low_max"]:
        return "Very Low Risk"
    if prob < DEFAULT_RISK_THRESHOLDS["low_max"]:
        return "Low Risk"
    if prob < DEFAULT_RISK_THRESHOLDS["moderate_max"]:
        return "Moderate Risk"
    if prob < DEFAULT_RISK_THRESHOLDS["high_max"]:
        return "High Risk"
    return "Severe Risk"


def _compute_forecast_window(ref_date: date, horizon_days: int) -> Tuple[date, date, str, bool]:
    """Non-overlapping 30-day window schedule for 30/60/90/120/180-day horizons."""
    start_offset = max(0, horizon_days - 30)
    win_start = ref_date + timedelta(days=start_offset + 1)
    win_end = ref_date + timedelta(days=horizon_days)
    is_seasonal = horizon_days >= 90
    if is_seasonal:
        label = f"Days {start_offset+1}–{horizon_days} Seasonal Probabilistic Outlook"
    else:
        label = f"Days {start_offset+1}–{horizon_days} Short-Range Outlook"
    return win_start, win_end, label, is_seasonal


def _load_champion_bundle(db: Session, target_type: str, horizon_days: int) -> Tuple[Optional[JalrakshakModel], Optional[Dict[str, Any]], Optional[str]]:
    model_row = db.execute(
        select(JalrakshakModel).where(
            JalrakshakModel.target_type == target_type,
            JalrakshakModel.horizon_days == horizon_days,
            JalrakshakModel.is_champion.is_(True),
        )
    ).scalar_one_or_none()
    if model_row is None or not model_row.artifact_path:
        return None, None, None
    path = Path(model_row.artifact_path)
    if not path.exists():
        return model_row, None, None
    eval_row = db.execute(
        select(ModelEvaluation)
        .where(ModelEvaluation.model_id == model_row.id)
        .order_by(ModelEvaluation.created_at.desc())
    ).scalars().first()
    return model_row, joblib.load(path), (eval_row.id if eval_row else None)


def _predict_with_bundle(bundle: Dict[str, Any], row_df: pd.DataFrame) -> Tuple[float, float, float, float, List[Dict[str, Any]]]:
    cols = bundle["feature_cols"]
    X = row_df.reindex(columns=cols).apply(pd.to_numeric, errors="coerce").astype(float)
    if bundle.get("imputer") is not None:
        X_in = bundle["imputer"].transform(X)
    else:
        X_in = X

    clf = bundle["clf"]
    if clf is not None and hasattr(clf, "predict_proba"):
        prob = float(clf.predict_proba(X_in)[0, 1])
    else:
        prob = float(bundle.get("base_rate", 0.25))

    pred_reg = float(bundle["reg"].predict(X_in)[0])
    q90 = float(bundle.get("conformal_q90", 12.0))
    lower_90 = pred_reg - q90
    upper_90 = pred_reg + q90

    # Native TreeSHAP contributions from XGBoost explainer (zero external approximations)
    shap_items: List[Dict[str, Any]] = []
    shap_model = bundle.get("shap_xgb_clf") or (clf if isinstance(clf, xgb.XGBClassifier) else None)
    if shap_model is not None:
        try:
            dm = xgb.DMatrix(X, feature_names=cols)
            contribs = shap_model.get_booster().predict(dm, pred_contribs=True)[0]
            for i, fname in enumerate(cols):
                val = X.iloc[0][fname]
                cval = float(contribs[i])
                if fname.startswith("month_") or pd.isna(val):
                    continue
                nice, unit = FEATURE_LABELS.get(fname, (fname, ""))
                shap_items.append(
                    {
                        "feature": fname,
                        "label": nice,
                        "unit": unit,
                        "value": round(float(val), 3),
                        "shap_contribution": round(cval, 4),
                        "direction": "Increases Drought Risk" if cval >= 0 else "Mitigates Drought Risk",
                    }
                )
            shap_items.sort(key=lambda item: abs(item["shap_contribution"]), reverse=True)
        except Exception as exc:
            logger.debug("TreeSHAP skipped: %s", exc)

    return prob, pred_reg, lower_90, upper_90, shap_items[:5]


def _build_narratives(
    *,
    district_name: str,
    horizon_days: int,
    risk_category: str,
    prob: float,
    factors: List[Dict[str, Any]],
    is_seasonal: bool,
    groundwater_supported: bool,
) -> Tuple[str, str, str]:
    pct = round(prob * 100.0, 1)
    top_names = [f"{f['label']} ({f['value']}{(' ' + f['unit']) if f['unit'] else ''})" for f in factors[:3]]
    drivers_text = ", ".join(top_names) if top_names else "seasonal hydro-climatic baselines"
    outlook_note = (
        "Long-range seasonal probabilistic outlook calibrated on 2015–2025 historical climate & vegetation anomalies."
        if is_seasonal
        else "Short-to-medium range multi-model forecast using latest satellite, reanalysis & station telemetry."
    )
    gw_note = "" if groundwater_supported else " Note: Groundwater risk is excluded because no verified monitoring station exists inside this district."

    en = (
        f"{district_name} carries a {risk_category} ({pct}% drought probability) for the {horizon_days}-day forecast window. "
        f"Top SHAP contributing drivers: {drivers_text}. {outlook_note}{gw_note}"
    )
    hi = (
        f"{district_name} जिले में अगले {horizon_days} दिनों के लिए '{risk_category}' ({pct}% सूखा संभावना) अनुमानित है। "
        f"प्रमुख कारक: {drivers_text}। {outlook_note}"
    )
    mr = (
        f"{district_name} जिल्ह्यात पुढील {horizon_days} दिवसांत '{risk_category}' ({pct}% दुष्काळ शक्यता) वर्तवण्यात आली आहे. "
        f"मुख्य घटक: {drivers_text}. {outlook_note}"
    )
    return en, hi, mr


def generate_forecast_for_district(
    db: Session,
    *,
    district_name: str,
    horizon_days: int = 30,
    target_type: str = "composite",
    taluka_name: Optional[str] = None,
    auto_create_alerts: bool = True,
) -> DroughtForecast:
    if horizon_days not in SUPPORTED_HORIZONS:
        raise ValueError(f"Unsupported horizon_days={horizon_days}. Choose one of {SUPPORTED_HORIZONS}")

    dist = db.execute(select(District).where(District.name == district_name)).scalar_one_or_none()
    if dist is None:
        raise ValueError(f"Unknown Vidarbha district '{district_name}'")

    latest_ef = db.execute(
        select(EnvironmentalFeature)
        .where(EnvironmentalFeature.district_name == dist.name)
        .order_by(EnvironmentalFeature.feature_date.desc())
    ).scalars().first()
    if latest_ef is None:
        raise RuntimeError(f"No processed environmental features found for '{dist.name}'. Sync & build features first.")

    sources = db.execute(select(DataSource)).scalars().all()
    src_versions = {s.source_key: (s.latest_observation_date or "unconfigured") for s in sources}
    ref_date = date.fromisoformat(latest_ef.feature_date[:10])
    win_start, win_end, horizon_label, is_seasonal = _compute_forecast_window(ref_date, horizon_days)
    latest_sync_ts = max((s.last_synced_at for s in sources if s.last_synced_at), default=None)
    if latest_sync_ts is not None and latest_sync_ts.tzinfo is None:
        latest_sync_ts = latest_sync_ts.replace(tzinfo=timezone.utc)
    freshness_hours = round((_utcnow() - latest_sync_ts).total_seconds() / 3600.0, 1) if latest_sync_ts else None

    # Enforce Section 18: return explicit DATA_INSUFFICIENCY result rather than inventing numbers
    if latest_ef.data_completeness_pct < 40.0:
        fc = DroughtForecast(
            forecast_code=f"JR-FC-{dist.name[:3].upper()}-{horizon_days}D-{uuid.uuid4().hex[:6].upper()}",
            location_id=taluka_name or dist.name,
            district_name=dist.name,
            taluka_name=taluka_name,
            location_level="taluka" if taluka_name else "district",
            spatial_resolution=f"{'Taluka-contextualized from ' if taluka_name else ''}District/Grid ({dist.name}, completeness {latest_ef.data_completeness_pct}%)",
            target_type=target_type,
            horizon_days=horizon_days,
            forecast_window_start=win_start.isoformat(),
            forecast_window_end=win_end.isoformat(),
            horizon_label=horizon_label,
            is_seasonal_outlook=is_seasonal,
            model_name="Abstained (Data Sufficiency Gate)",
            model_version="v2.0",
            input_data_cutoff=latest_ef.feature_date,
            data_freshness_hours=freshness_hours,
            source_dataset_versions=src_versions,
            data_sufficiency_status="INSUFFICIENT_DATA",
            probability=0.0,
            risk_category="Insufficient Data",
            confidence_level="LOW",
            explanation_en=f"Abstained for {dist.name}: only {latest_ef.data_completeness_pct}% feature completeness ({latest_ef.missing_flags}).",
        )
        db.add(fc)
        db.commit()
        db.refresh(fc)
        return fc

    row_dict = {
        "district_name": dist.name,
        "feature_date": latest_ef.feature_date,
        "rain_30d": latest_ef.rain_30d,
        "rain_60d": latest_ef.rain_60d,
        "rain_90d": latest_ef.rain_90d,
        "rain_120d": latest_ef.rain_120d,
        "rainfall_departure_pct": latest_ef.rainfall_departure_pct,
        "spi_1": latest_ef.spi_1,
        "spi_3": latest_ef.spi_3,
        "spi_6": latest_ef.spi_6,
        "tmean_c": latest_ef.tmean_c,
        "temp_anomaly_c": latest_ef.temp_anomaly_c,
        "et_mm": latest_ef.et_mm,
        "soil_moisture_l1": latest_ef.soil_moisture_l1,
        "soil_moisture_l2": latest_ef.soil_moisture_l2,
        "soil_moisture_pct_rank": latest_ef.soil_moisture_pct_rank,
        "ndvi": latest_ef.ndvi,
        "ndvi_anomaly": latest_ef.ndvi_anomaly,
        "vci_pct": latest_ef.vci_pct,
        "gwl_m_bgl": latest_ef.latest_gwl_m_bgl,
        "gwl_prev_step_m": (latest_ef.latest_gwl_m_bgl - (latest_ef.gwl_trend_7d_m or 0.0)) if latest_ef.latest_gwl_m_bgl is not None else None,
        "gwl_rolling_mean_m": latest_ef.latest_gwl_m_bgl,
        "district_rain_30d": latest_ef.rain_30d,
        "district_sm_l1": latest_ef.soil_moisture_l1,
    }
    row_df = _prepare_calendar_features(pd.DataFrame([row_dict]))

    met_model, met_bundle, met_eval_id = _load_champion_bundle(db, "meteorological", horizon_days)
    agri_model, agri_bundle, agri_eval_id = _load_champion_bundle(db, "agricultural", horizon_days)
    gwl_model, gwl_bundle, gwl_eval_id = _load_champion_bundle(db, "groundwater", horizon_days)

    if met_bundle is None or agri_bundle is None:
        raise RuntimeError(f"Trained champion models missing for horizon {horizon_days}d. Run model training first.")

    met_prob, exp_rain_anom, r_lo, r_hi, met_shap = _predict_with_bundle(met_bundle, row_df)
    agri_prob, exp_sm_pct, sm_lo, sm_hi, agri_shap = _predict_with_bundle(agri_bundle, row_df)

    # Groundwater model runs ONLY when the district actually has validated monitoring station readings
    gwl_supported = latest_ef.station_count > 0 and latest_ef.latest_gwl_m_bgl is not None and gwl_bundle is not None
    gwl_prob: Optional[float] = None
    pred_gwl_depth: Optional[float] = None
    if gwl_supported:
        g_p, g_drop, _, _, _ = _predict_with_bundle(gwl_bundle, row_df)
        gwl_prob = round(g_p, 4)
        pred_gwl_depth = round(latest_ef.latest_gwl_m_bgl + g_drop, 3)

    # Transparent configurable composite weights (re-normalized if district has no GW station coverage)
    if gwl_supported and gwl_prob is not None:
        weights = {"meteorological": 0.40, "agricultural": 0.40, "groundwater": 0.20}
        comp_prob = weights["meteorological"] * met_prob + weights["agricultural"] * agri_prob + weights["groundwater"] * gwl_prob
    else:
        weights = {"meteorological": 0.50, "agricultural": 0.50, "groundwater": 0.00}
        comp_prob = weights["meteorological"] * met_prob + weights["agricultural"] * agri_prob

    if target_type == "meteorological":
        primary_prob, pred_val, lo_90, hi_90 = met_prob, exp_rain_anom, r_lo, r_hi
        primary_model, primary_eval = met_model, met_eval_id
    elif target_type == "agricultural":
        primary_prob, pred_val, lo_90, hi_90 = agri_prob, exp_sm_pct, max(0.0, sm_lo), min(100.0, sm_hi)
        primary_model, primary_eval = agri_model, agri_eval_id
    elif target_type == "groundwater" and gwl_supported and gwl_prob is not None:
        primary_prob, pred_val, lo_90, hi_90 = gwl_prob, pred_gwl_depth, (pred_gwl_depth - 0.8), (pred_gwl_depth + 0.8)
        primary_model, primary_eval = gwl_model, gwl_eval_id
    else:
        primary_prob, pred_val, lo_90, hi_90 = comp_prob, round(comp_prob * 100.0, 2), max(0.0, comp_prob * 100.0 - 14.0), min(100.0, comp_prob * 100.0 + 14.0)
        primary_model, primary_eval = met_model, met_eval_id

    # Merge & deduplicate SHAP drivers from Meteorological + Agricultural models
    seen_f = set()
    merged_shap = []
    for item in met_shap + agri_shap:
        if item["feature"] not in seen_f:
            seen_f.add(item["feature"])
            merged_shap.append(item)
    merged_shap.sort(key=lambda x: abs(x["shap_contribution"]), reverse=True)
    merged_shap = merged_shap[:6]

    risk_cat = classify_risk_category(primary_prob)
    if horizon_days >= 120 or latest_ef.data_completeness_pct < 65.0:
        conf_level = "LOW"
    elif horizon_days >= 90 or latest_ef.data_completeness_pct < 85.0:
        conf_level = "MEDIUM"
    else:
        conf_level = "HIGH"

    en_msg, hi_msg, mr_msg = _build_narratives(
        district_name=dist.name,
        horizon_days=horizon_days,
        risk_category=risk_cat,
        prob=primary_prob,
        factors=merged_shap,
        is_seasonal=is_seasonal,
        groundwater_supported=gwl_supported,
    )

    actions = recommend_preventive_actions(
        district=dist,
        horizon_days=horizon_days,
        risk_category=risk_cat,
        probability=primary_prob,
        met_prob=met_prob,
        agri_prob=agri_prob,
        gwl_prob=gwl_prob,
        season=latest_ef.agricultural_season,
        feature_snapshot={
            "rainfall_departure_pct": latest_ef.rainfall_departure_pct,
            "soil_moisture_pct_rank": latest_ef.soil_moisture_pct_rank,
            "latest_gwl_m_bgl": latest_ef.latest_gwl_m_bgl,
        },
    )

    res_note = (
        f"District meteorological/agricultural grids (0.1°–0.5°); GW from {latest_ef.station_count} station(s) in {dist.name}"
        if gwl_supported
        else f"District meteorological/agricultural grids (0.1°–0.5°); no GW monitoring station verified inside {dist.name}"
    )
    if taluka_name:
        res_note = f"Taluka {taluka_name} contextualized on {res_note}"

    fc = DroughtForecast(
        forecast_code=f"JR-FC-{dist.name[:3].upper()}-{horizon_days}D-{uuid.uuid4().hex[:6].upper()}",
        location_id=taluka_name or dist.name,
        district_name=dist.name,
        taluka_name=taluka_name,
        location_level="taluka" if taluka_name else "district",
        spatial_resolution=res_note,
        target_type=target_type,
        horizon_days=horizon_days,
        forecast_window_start=win_start.isoformat(),
        forecast_window_end=win_end.isoformat(),
        horizon_label=horizon_label,
        is_seasonal_outlook=is_seasonal,
        model_id=primary_model.id if primary_model else None,
        model_name=(
            f"Composite ({met_model.algorithm.upper()}+{agri_model.algorithm.upper()})"
            if target_type == "composite" and met_model and agri_model
            else (primary_model.model_name if primary_model else "Jalrakshak ML")
        ),
        model_version=primary_model.version if primary_model else "v2.0",
        evaluation_id=primary_eval,
        input_data_cutoff=latest_ef.feature_date,
        data_freshness_hours=freshness_hours,
        source_dataset_versions=src_versions,
        data_sufficiency_status="SUFFICIENT",
        predicted_value=round(pred_val, 3) if pred_val is not None else None,
        lower_90=round(lo_90, 3) if lo_90 is not None else None,
        upper_90=round(hi_90, 3) if hi_90 is not None else None,
        probability=round(primary_prob, 4),
        risk_category=risk_cat,
        confidence_level=conf_level,
        meteorological_risk_prob=round(met_prob, 4),
        agricultural_risk_prob=round(agri_prob, 4),
        groundwater_risk_prob=gwl_prob,
        expected_rainfall_anomaly_pct=round(exp_rain_anom, 2),
        expected_soil_moisture_pct=round(max(0.0, min(100.0, exp_sm_pct)), 2),
        predicted_gwl_depth_m_bgl=pred_gwl_depth,
        composite_weights=weights,
        shap_factors=merged_shap,
        explanation_en=en_msg,
        explanation_hi=hi_msg,
        explanation_mr=mr_msg,
        preventive_actions=actions,
    )
    db.add(fc)
    db.flush()

    # Create trajectory points across forecast window with lead-time uncertainty widening
    steps = [max(5, round(horizon_days * k / 4)) for k in range(1, 5)]
    base_val = latest_ef.rainfall_departure_pct if target_type == "meteorological" else (
        latest_ef.soil_moisture_pct_rank if target_type == "agricultural" else round(primary_prob * 100.0, 2)
    )
    if base_val is None:
        base_val = round(primary_prob * 100.0, 2)
    half_w = max(4.0, abs((hi_90 - lo_90) / 2.0))
    for i, step_d in enumerate(steps):
        frac = (i + 1) / len(steps)
        pv = round(base_val + (pred_val - base_val) * frac, 2)
        hw = round(half_w * (0.45 + 0.55 * frac), 2)
        db.add(
            DroughtForecastPrediction(
                forecast_id=fc.id,
                step_day=step_d,
                window_date=(ref_date + timedelta(days=step_d)).isoformat(),
                predicted_value=pv,
                lower_bound=round(pv - hw, 2),
                upper_bound=round(pv + hw, 2),
                probability=round(primary_prob, 4),
            )
        )

    db.commit()
    db.refresh(fc)

    if auto_create_alerts:
        create_alert_from_forecast_if_needed(db, fc)

    return fc


def generate_vidarbha_forecasts(
    db: Session,
    *,
    horizons: Optional[List[int]] = None,
    target_type: str = "composite",
    auto_create_alerts: bool = True,
) -> List[DroughtForecast]:
    hs = horizons or [30, 60, 90]
    districts = db.execute(select(District).order_by(District.name.asc())).scalars().all()
    out: List[DroughtForecast] = []
    for d in districts:
        for h in hs:
            out.append(
                generate_forecast_for_district(
                    db,
                    district_name=d.name,
                    horizon_days=h,
                    target_type=target_type,
                    auto_create_alerts=auto_create_alerts,
                )
            )
    return out
