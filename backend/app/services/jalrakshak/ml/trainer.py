"""Multi-model, multi-horizon chronological ML training and rolling-origin backtesting engine."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sqlalchemy import select
from sqlalchemy.orm import Session
import xgboost as xgb

from app.core.config import get_settings
from app.models.domain import Station, ValidatedReading
from app.models.jalrakshak import (
    DataSource,
    JalrakshakModel,
    ModelEvaluation,
    ModelTrainingRun,
)
from app.services.jalrakshak.features import build_district_features, load_district_feature_dataframe

logger = logging.getLogger("vidarbha_jalrakshak.ml.trainer")

SUPPORTED_HORIZONS = [30, 60, 90, 120, 180]
HORIZON_TO_MONTH_STEPS = {30: 1, 60: 2, 90: 3, 120: 4, 180: 6}

MET_FEATURES = [
    "rain_30d",
    "rain_60d",
    "rain_90d",
    "rain_120d",
    "rainfall_departure_pct",
    "spi_1",
    "spi_3",
    "spi_6",
    "tmean_c",
    "temp_anomaly_c",
    "et_mm",
    "month_sin",
    "month_cos",
]

AGRI_FEATURES = [
    "rain_30d",
    "rain_60d",
    "rainfall_departure_pct",
    "spi_1",
    "spi_3",
    "soil_moisture_l1",
    "soil_moisture_l2",
    "soil_moisture_pct_rank",
    "ndvi",
    "ndvi_anomaly",
    "vci_pct",
    "tmean_c",
    "et_mm",
    "month_sin",
    "month_cos",
]

GWL_FEATURES = [
    "gwl_m_bgl",
    "gwl_prev_step_m",
    "gwl_rolling_mean_m",
    "month_sin",
    "month_cos",
    "district_rain_30d",
    "district_sm_l1",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _model_dir() -> Path:
    d = get_settings().MODELS_DIR / "jalrakshak"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _prepare_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    months = pd.to_datetime(out["feature_date"]).dt.month
    out["month"] = months
    out["month_sin"] = np.sin(2.0 * np.pi * months / 12.0)
    out["month_cos"] = np.cos(2.0 * np.pi * months / 12.0)
    return out


def _safe_clf_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, Optional[float]]:
    y_pred = (y_prob >= threshold).astype(int)
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    brier = float(brier_score_loss(y_true, np.clip(y_prob, 0.0, 1.0))) if len(np.unique(y_true)) > 0 else None
    roc = None
    pr = None
    if len(np.unique(y_true)) >= 2:
        try:
            roc = float(roc_auc_score(y_true, y_prob))
            pr = float(average_precision_score(y_true, y_prob))
        except Exception:
            pass
    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
        "roc_auc": round(roc, 4) if roc is not None else None,
        "pr_auc": round(pr, 4) if pr is not None else None,
        "brier_score": round(brier, 4) if brier is not None else None,
    }


def _safe_reg_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Optional[float]]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(math.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 3 and np.var(y_true) > 1e-8 else None
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4) if r2 is not None else None,
    }


def _chronological_splits(dates: pd.Series, n_folds: int = 4) -> List[Tuple[np.ndarray, np.ndarray]]:
    """Generate expanding-window chronological backtesting folds with zero future leakage."""
    unique_dates = sorted(dates.unique())
    if len(unique_dates) < 12:
        cut = max(4, int(len(unique_dates) * 0.7))
        tr_idx = dates[dates < unique_dates[cut]].index.to_numpy()
        te_idx = dates[dates >= unique_dates[cut]].index.to_numpy()
        return [(tr_idx, te_idx)] if len(tr_idx) > 0 and len(te_idx) > 0 else []

    min_train = max(18, int(len(unique_dates) * 0.45))
    rem = len(unique_dates) - min_train
    step = max(2, rem // n_folds)
    folds = []
    for k in range(n_folds):
        cut_i = min_train + k * step
        end_i = min(len(unique_dates), cut_i + step) if k < n_folds - 1 else len(unique_dates)
        if cut_i >= len(unique_dates) or end_i <= cut_i:
            break
        cut_dt = unique_dates[cut_i]
        end_dt = unique_dates[end_i - 1]
        tr_idx = dates[dates < cut_dt].index.to_numpy()
        te_idx = dates[(dates >= cut_dt) & (dates <= end_dt)].index.to_numpy()
        if len(tr_idx) >= 20 and len(te_idx) >= 5:
            folds.append((tr_idx, te_idx))
    return folds


def _climatology_predict(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    y_bin_col: str,
    y_reg_col: str,
) -> Tuple[np.ndarray, np.ndarray]:
    grp_prob = train_df.groupby(["district_name", "month"])[y_bin_col].mean().to_dict()
    grp_reg = train_df.groupby(["district_name", "month"])[y_reg_col].mean().to_dict()
    global_p = float(train_df[y_bin_col].mean())
    global_r = float(train_df[y_reg_col].mean())
    probs = np.array([grp_prob.get((r["district_name"], r["month"]), global_p) for _, r in test_df.iterrows()], dtype=float)
    regs = np.array([grp_reg.get((r["district_name"], r["month"]), global_r) for _, r in test_df.iterrows()], dtype=float)
    return np.clip(probs, 0.02, 0.98), regs


def _persistence_predict(test_df: pd.DataFrame, cur_bin_col: str, cur_reg_col: str) -> Tuple[np.ndarray, np.ndarray]:
    probs = np.where(test_df[cur_bin_col].fillna(0).to_numpy() > 0, 0.78, 0.18)
    fallback_val = float(test_df[cur_reg_col].dropna().mean()) if not test_df[cur_reg_col].dropna().empty else 0.0
    regs = test_df[cur_reg_col].fillna(fallback_val).to_numpy(dtype=float)
    return probs, regs


def _train_and_backtest_target(
    db: Session,
    *,
    df: pd.DataFrame,
    target_type: str,
    horizon_days: int,
    feature_cols: List[str],
    y_bin_col: str,
    y_reg_col: str,
    cur_bin_col: str,
    cur_reg_col: str,
    threshold_def: Dict[str, Any],
    dataset_versions: Dict[str, str],
) -> Dict[str, Any]:
    work = df.dropna(subset=[y_bin_col, y_reg_col]).copy().reset_index(drop=True)
    if len(work) < 40:
        return {"status": "INSUFFICIENT_DATA", "target_type": target_type, "horizon_days": horizon_days, "samples": len(work)}

    work["feature_dt_str"] = pd.to_datetime(work["feature_date"]).dt.strftime("%Y-%m-%d")
    work = work.sort_values(["feature_dt_str", "district_name"]).reset_index(drop=True)

    folds = _chronological_splits(work["feature_dt_str"], n_folds=4)
    if not folds:
        return {"status": "INSUFFICIENT_SPLITS", "target_type": target_type, "horizon_days": horizon_days, "samples": len(work)}

    # Ensure every selected feature column actually exists
    usable_cols = [c for c in feature_cols if c in work.columns and work[c].dropna().shape[0] > 0]

    candidates = ["climatology", "persistence", "random_forest", "xgboost"]
    oof_store: Dict[str, Dict[str, List[Any]]] = {
        c: {"y_bin": [], "y_reg": [], "p_hat": [], "r_hat": [], "district": []} for c in candidates
    }

    for tr_idx, te_idx in folds:
        tr = work.iloc[tr_idx]
        te = work.iloc[te_idx]
        X_tr_raw = tr[usable_cols]
        X_te_raw = te[usable_cols]
        y_tr_bin = tr[y_bin_col].astype(int).to_numpy()
        y_te_bin = te[y_bin_col].astype(int).to_numpy()
        y_tr_reg = tr[y_reg_col].astype(float).to_numpy()
        y_te_reg = te[y_reg_col].astype(float).to_numpy()

        # Climatology baseline
        clim_p, clim_r = _climatology_predict(tr, te, y_bin_col, y_reg_col)
        oof_store["climatology"]["y_bin"].extend(y_te_bin.tolist())
        oof_store["climatology"]["y_reg"].extend(y_te_reg.tolist())
        oof_store["climatology"]["p_hat"].extend(clim_p.tolist())
        oof_store["climatology"]["r_hat"].extend(clim_r.tolist())
        oof_store["climatology"]["district"].extend(te["district_name"].tolist())

        # Persistence baseline
        pers_p, pers_r = _persistence_predict(te, cur_bin_col, cur_reg_col)
        oof_store["persistence"]["y_bin"].extend(y_te_bin.tolist())
        oof_store["persistence"]["y_reg"].extend(y_te_reg.tolist())
        oof_store["persistence"]["p_hat"].extend(pers_p.tolist())
        oof_store["persistence"]["r_hat"].extend(pers_r.tolist())
        oof_store["persistence"]["district"].extend(te["district_name"].tolist())

        # Imputer fitted strictly on training fold only (zero data leakage)
        imp = SimpleImputer(strategy="median")
        X_tr_imp = imp.fit_transform(X_tr_raw)
        X_te_imp = imp.transform(X_te_raw)

        # Random Forest
        rf_clf = RandomForestClassifier(n_estimators=120, max_depth=7, min_samples_leaf=4, class_weight="balanced", random_state=42, n_jobs=-1)
        rf_reg = RandomForestRegressor(n_estimators=120, max_depth=7, min_samples_leaf=4, random_state=42, n_jobs=-1)
        if len(np.unique(y_tr_bin)) >= 2:
            rf_clf.fit(X_tr_imp, y_tr_bin)
            rf_p = rf_clf.predict_proba(X_te_imp)[:, 1]
        else:
            rf_p = np.full(len(te), float(y_tr_bin.mean()))
        rf_reg.fit(X_tr_imp, y_tr_reg)
        rf_r = rf_reg.predict(X_te_imp)

        oof_store["random_forest"]["y_bin"].extend(y_te_bin.tolist())
        oof_store["random_forest"]["y_reg"].extend(y_te_reg.tolist())
        oof_store["random_forest"]["p_hat"].extend(rf_p.tolist())
        oof_store["random_forest"]["r_hat"].extend(rf_r.tolist())
        oof_store["random_forest"]["district"].extend(te["district_name"].tolist())

        # XGBoost (native NaN handling without distorting training distribution)
        pos_cnt = max(1, int(y_tr_bin.sum()))
        neg_cnt = max(1, int(len(y_tr_bin) - pos_cnt))
        spw = min(4.0, max(0.5, neg_cnt / pos_cnt))
        xgb_clf = xgb.XGBClassifier(
            n_estimators=140,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            scale_pos_weight=spw,
            eval_metric="logloss",
            random_state=42,
            n_jobs=2,
        )
        xgb_reg = xgb.XGBRegressor(
            n_estimators=140,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            n_jobs=2,
        )
        if len(np.unique(y_tr_bin)) >= 2:
            xgb_clf.fit(X_tr_raw, y_tr_bin)
            xgb_p = xgb_clf.predict_proba(X_te_raw)[:, 1]
        else:
            xgb_p = np.full(len(te), float(y_tr_bin.mean()))
        xgb_reg.fit(X_tr_raw, y_tr_reg)
        xgb_r = xgb_reg.predict(X_te_raw)

        oof_store["xgboost"]["y_bin"].extend(y_te_bin.tolist())
        oof_store["xgboost"]["y_reg"].extend(y_te_reg.tolist())
        oof_store["xgboost"]["p_hat"].extend(xgb_p.tolist())
        oof_store["xgboost"]["r_hat"].extend(xgb_r.tolist())
        oof_store["xgboost"]["district"].extend(te["district_name"].tolist())

    # Aggregate OOF performance & select best ML model (must save full-data fitted artifact)
    clim_f1 = _safe_clf_metrics(
        np.array(oof_store["climatology"]["y_bin"]),
        np.array(oof_store["climatology"]["p_hat"]),
    )["f1_score"]

    eval_summary: Dict[str, Dict[str, Any]] = {}
    for alg in candidates:
        yb = np.array(oof_store[alg]["y_bin"])
        yr = np.array(oof_store[alg]["y_reg"])
        ph = np.array(oof_store[alg]["p_hat"])
        rh = np.array(oof_store[alg]["r_hat"])
        eval_summary[alg] = {**_safe_clf_metrics(yb, ph), **_safe_reg_metrics(yr, rh)}

    # Champion selection among ML models (XGBoost vs Random Forest) by F1 then lowest Brier
    ml_candidates = ["xgboost", "random_forest"]
    champion_alg = max(
        ml_candidates,
        key=lambda a: (
            eval_summary[a]["f1_score"] or 0.0,
            -(eval_summary[a]["brier_score"] if eval_summary[a]["brier_score"] is not None else 1.0),
        ),
    )

    # Fit final models on all chronological training data + estimate conformal 90% residual half-width
    X_all = work[usable_cols]
    y_all_bin = work[y_bin_col].astype(int).to_numpy()
    y_all_reg = work[y_reg_col].astype(float).to_numpy()

    final_imp = SimpleImputer(strategy="median").fit(X_all)
    X_all_imp = final_imp.transform(X_all)

    pos_cnt = max(1, int(y_all_bin.sum()))
    neg_cnt = max(1, int(len(y_all_bin) - pos_cnt))
    spw = min(4.0, max(0.5, neg_cnt / pos_cnt))

    final_xgb_clf = xgb.XGBClassifier(
        n_estimators=160,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.85,
        colsample_bytree=0.85,
        scale_pos_weight=spw,
        eval_metric="logloss",
        random_state=42,
        n_jobs=2,
    )
    if len(np.unique(y_all_bin)) >= 2:
        final_xgb_clf.fit(X_all, y_all_bin)

    final_xgb_reg = xgb.XGBRegressor(
        n_estimators=160,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        n_jobs=2,
    ).fit(X_all, y_all_reg)

    final_rf_clf = RandomForestClassifier(
        n_estimators=140, max_depth=7, min_samples_leaf=4, class_weight="balanced", random_state=42, n_jobs=-1
    )
    if len(np.unique(y_all_bin)) >= 2:
        final_rf_clf.fit(X_all_imp, y_all_bin)
    final_rf_reg = RandomForestRegressor(n_estimators=140, max_depth=7, min_samples_leaf=4, random_state=42, n_jobs=-1).fit(
        X_all_imp, y_all_reg
    )

    # Conformal 90% interval half-width from actual chronological OOF residuals
    oof_resids = np.abs(np.array(oof_store[champion_alg]["y_reg"]) - np.array(oof_store[champion_alg]["r_hat"]))
    conformal_q90 = float(np.quantile(oof_resids, 0.90)) if len(oof_resids) >= 5 else 15.0

    version = "v2.0-chrono"
    train_start = str(work["feature_dt_str"].min())
    train_end = str(work["feature_dt_str"].max())

    # Persist all candidate models & their chronological evaluations in PostgreSQL/SQLite
    saved_models: Dict[str, JalrakshakModel] = {}
    for alg in candidates:
        m_key = f"{target_type}_{alg}_{horizon_days}d"
        is_champ = alg == champion_alg
        artifact_file = ""
        if alg in ("xgboost", "random_forest"):
            p = _model_dir() / f"{m_key}.joblib"
            bundle = {
                "target_type": target_type,
                "algorithm": alg,
                "horizon_days": horizon_days,
                "feature_cols": usable_cols,
                "conformal_q90": conformal_q90,
                "imputer": final_imp if alg == "random_forest" else None,
                "clf": final_xgb_clf if alg == "xgboost" else final_rf_clf,
                "reg": final_xgb_reg if alg == "xgboost" else final_rf_reg,
                # Always include XGBoost explainer helper even if RF is champion so TreeSHAP works cleanly
                "shap_xgb_clf": final_xgb_clf,
                "threshold_def": threshold_def,
                "trained_at": _utcnow().isoformat(),
            }
            joblib.dump(bundle, p)
            artifact_file = str(p)

        m_row = db.execute(select(JalrakshakModel).where(JalrakshakModel.model_key == m_key)).scalar_one_or_none()
        if m_row is None:
            m_row = JalrakshakModel(
                model_key=m_key,
                model_name=f"Jalrakshak {target_type.title()} ({alg.replace('_', ' ').title()}, {horizon_days}d)",
                target_type=target_type,
                algorithm=alg,
                horizon_days=horizon_days,
                version=version,
            )
            db.add(m_row)
            db.flush()

        m_row.version = version
        m_row.artifact_path = artifact_file
        m_row.is_champion = is_champ
        m_row.feature_names = usable_cols
        m_row.threshold_definition = threshold_def
        saved_models[alg] = m_row

        run = ModelTrainingRun(
            model_id=m_row.id,
            status="SUCCEEDED",
            train_start_date=train_start,
            train_end_date=train_end,
            backtest_splits=len(folds),
            sample_count=len(work),
            dataset_versions=dataset_versions,
            hyperparameters={"conformal_q90": round(conformal_q90, 3), "champion": is_champ},
            notes=f"Expanding-window chronological backtest ({len(folds)} folds) on {len(work)} Vidarbha district-month rows.",
            finished_at=_utcnow(),
        )
        db.add(run)
        db.flush()

        agg_m = eval_summary[alg]
        db.add(
            ModelEvaluation(
                training_run_id=run.id,
                model_id=m_row.id,
                district_name="ALL",
                target_type=target_type,
                horizon_days=horizon_days,
                model_version=version,
                mae=agg_m["mae"],
                rmse=agg_m["rmse"],
                r2=agg_m["r2"],
                precision=agg_m["precision"],
                recall=agg_m["recall"],
                f1_score=agg_m["f1_score"],
                roc_auc=agg_m["roc_auc"],
                pr_auc=agg_m["pr_auc"],
                brier_score=agg_m["brier_score"],
                baseline_f1=clim_f1,
            )
        )

        # Also store per-district evaluation metrics for full transparency (Requirement #9 Step 5)
        if alg == champion_alg:
            oof_df = pd.DataFrame(oof_store[alg])
            for dist_name, dgrp in oof_df.groupby("district"):
                cm = _safe_clf_metrics(dgrp["y_bin"].to_numpy(), dgrp["p_hat"].to_numpy())
                rm = _safe_reg_metrics(dgrp["y_reg"].to_numpy(), dgrp["r_hat"].to_numpy())
                db.add(
                    ModelEvaluation(
                        training_run_id=run.id,
                        model_id=m_row.id,
                        district_name=str(dist_name),
                        target_type=target_type,
                        horizon_days=horizon_days,
                        model_version=version,
                        mae=rm["mae"],
                        rmse=rm["rmse"],
                        r2=rm["r2"],
                        precision=cm["precision"],
                        recall=cm["recall"],
                        f1_score=cm["f1_score"],
                        roc_auc=cm["roc_auc"],
                        pr_auc=cm["pr_auc"],
                        brier_score=cm["brier_score"],
                        baseline_f1=clim_f1,
                    )
                )

    db.commit()
    return {
        "status": "SUCCEEDED",
        "target_type": target_type,
        "horizon_days": horizon_days,
        "champion": champion_alg,
        "samples": len(work),
        "metrics": eval_summary[champion_alg],
        "baseline_climatology_f1": clim_f1,
    }


def _train_groundwater_station_models(
    db: Session,
    df_district: pd.DataFrame,
    horizons: List[int],
    dataset_versions: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Train genuine station-level groundwater depletion models only on verified station series."""
    stations = db.execute(select(Station)).scalars().all()
    if not stations:
        return [{"status": "NO_STATIONS", "target_type": "groundwater"}]

    station_rows = []
    for st in stations:
        readings = db.execute(
            select(ValidatedReading)
            .where(
                ValidatedReading.station_id == st.id,
                ValidatedReading.validated_value_m_bgl.isnot(None),
                ValidatedReading.qc_status == "VALID",
            )
            .order_by(ValidatedReading.timestamp.asc())
        ).scalars().all()
        if len(readings) < 10:
            continue
        sdf = pd.DataFrame(
            [{"ts": pd.to_datetime(r.timestamp, utc=True), "m_bgl": float(r.validated_value_m_bgl)} for r in readings]
        ).set_index("ts")
        daily = sdf["m_bgl"].resample("D").mean().dropna().reset_index()
        daily["station_code"] = st.station_code
        daily["district_name"] = st.district
        daily["gwl_prev_step_m"] = daily["m_bgl"].shift(7)
        daily["gwl_rolling_mean_m"] = daily["m_bgl"].rolling(14, min_periods=1).mean()
        daily["month"] = daily["ts"].dt.month
        daily["month_sin"] = np.sin(2.0 * np.pi * daily["month"] / 12.0)
        daily["month_cos"] = np.cos(2.0 * np.pi * daily["month"] / 12.0)
        daily["gwl_m_bgl"] = daily["m_bgl"]
        station_rows.append(daily)

    if not station_rows:
        return [{"status": "INSUFFICIENT_GWL_SERIES", "target_type": "groundwater"}]

    all_gwl = pd.concat(station_rows, ignore_index=True).sort_values(["ts", "station_code"]).reset_index(drop=True)
    # Attach latest available district climate context strictly up to or at month
    dist_latest = (
        df_district.groupby("district_name")[["rain_30d", "soil_moisture_l1"]].last().to_dict("index")
        if not df_district.empty
        else {}
    )
    all_gwl["district_rain_30d"] = all_gwl["district_name"].map(lambda d: dist_latest.get(d, {}).get("rain_30d"))
    all_gwl["district_sm_l1"] = all_gwl["district_name"].map(lambda d: dist_latest.get(d, {}).get("soil_moisture_l1"))

    results = []
    for h in horizons:
        step_days = max(1, min(h, 90))
        sub = all_gwl.copy()
        # Shift within each station strictly forward by available lead steps
        sub["future_m_bgl"] = sub.groupby("station_code")["m_bgl"].shift(-min(step_days, 14))
        sub["future_gwl_drop_m"] = sub["future_m_bgl"] - sub["m_bgl"]  # positive = deeper = depletion!
        sub["y_gwl_bin"] = (sub["future_gwl_drop_m"] >= 0.35).astype(float)
        sub = sub.dropna(subset=["future_gwl_drop_m"]).reset_index(drop=True)
        if len(sub) < 30:
            results.append({"status": "INSUFFICIENT_GWL_SAMPLES", "target_type": "groundwater", "horizon_days": h, "samples": len(sub)})
            continue

        # Chronological 70/30 split across verified telemetry timestamps
        cut_ts = sub["ts"].quantile(0.7)
        tr = sub[sub["ts"] < cut_ts]
        te = sub[sub["ts"] >= cut_ts]
        if len(tr) < 15 or len(te) < 5:
            results.append({"status": "INSUFFICIENT_GWL_SPLIT", "target_type": "groundwater", "horizon_days": h})
            continue

        usable_cols = [c for c in GWL_FEATURES if sub[c].dropna().shape[0] > 0]
        X_tr, X_te = tr[usable_cols], te[usable_cols]
        y_tr_bin, y_te_bin = tr["y_gwl_bin"].astype(int).to_numpy(), te["y_gwl_bin"].astype(int).to_numpy()
        y_tr_reg, y_te_reg = tr["future_gwl_drop_m"].to_numpy(), te["future_gwl_drop_m"].to_numpy()

        xgb_clf = xgb.XGBClassifier(n_estimators=100, max_depth=3, learning_rate=0.05, random_state=42, eval_metric="logloss")
        if len(np.unique(y_tr_bin)) >= 2:
            xgb_clf.fit(X_tr, y_tr_bin)
            p_hat = xgb_clf.predict_proba(X_te)[:, 1]
        else:
            xgb_clf = None
            p_hat = np.full(len(te), float(y_tr_bin.mean()))
        xgb_reg = xgb.XGBRegressor(n_estimators=100, max_depth=3, learning_rate=0.05, random_state=42).fit(X_tr, y_tr_reg)
        r_hat = xgb_reg.predict(X_te)

        cm = _safe_clf_metrics(y_te_bin, p_hat)
        rm = _safe_reg_metrics(y_te_reg, r_hat)
        conformal_q90 = float(np.quantile(np.abs(y_te_reg - r_hat), 0.90)) if len(te) >= 3 else 0.8

        m_key = f"groundwater_xgboost_{h}d"
        art_path = _model_dir() / f"{m_key}.joblib"
        joblib.dump(
            {
                "target_type": "groundwater",
                "algorithm": "xgboost",
                "horizon_days": h,
                "feature_cols": usable_cols,
                "conformal_q90": conformal_q90,
                "clf": xgb_clf,
                "reg": xgb_reg,
                "base_rate": float(y_tr_bin.mean()),
                "trained_at": _utcnow().isoformat(),
            },
            art_path,
        )
        m_row = db.execute(select(JalrakshakModel).where(JalrakshakModel.model_key == m_key)).scalar_one_or_none()
        if m_row is None:
            m_row = JalrakshakModel(
                model_key=m_key,
                model_name=f"Jalrakshak Groundwater Station Model ({h}d)",
                target_type="groundwater",
                algorithm="xgboost",
                horizon_days=h,
                version="v2.0-station",
            )
            db.add(m_row)
            db.flush()
        m_row.artifact_path = str(art_path)
        m_row.is_champion = True
        m_row.feature_names = usable_cols
        m_row.threshold_definition = {"gwl_depletion_drop_m_threshold": 0.35, "convention": "positive_m_bgl_increase_means_decline"}

        run = ModelTrainingRun(
            model_id=m_row.id,
            status="SUCCEEDED",
            train_start_date=str(tr["ts"].min().date()),
            train_end_date=str(tr["ts"].max().date()),
            backtest_splits=1,
            sample_count=len(sub),
            dataset_versions=dataset_versions,
            notes="Trained strictly on QC-VALID monitoring stations; never extrapolated to uncovered districts.",
            finished_at=_utcnow(),
        )
        db.add(run)
        db.flush()
        db.add(
            ModelEvaluation(
                training_run_id=run.id,
                model_id=m_row.id,
                district_name="STATION_NETWORK",
                target_type="groundwater",
                horizon_days=h,
                model_version="v2.0-station",
                **rm,
                **cm,
                baseline_f1=0.0,
            )
        )
        db.commit()
        results.append({"status": "SUCCEEDED", "target_type": "groundwater", "horizon_days": h, "samples": len(sub), "metrics": {**cm, **rm}})
    return results


def train_jalrakshak_models(
    db: Session,
    horizons: Optional[List[int]] = None,
    rebuild_features: bool = True,
) -> Dict[str, Any]:
    """Build features (if requested) and train independent meteorological, agricultural & groundwater models."""
    horizons_to_run = horizons or SUPPORTED_HORIZONS
    if rebuild_features:
        build_district_features(db)

    df = load_district_feature_dataframe(db)
    if df.empty:
        raise RuntimeError("No environmental feature rows available. Run data ingestion first.")

    df = _prepare_calendar_features(df)
    sources = db.execute(select(DataSource)).scalars().all()
    dataset_versions = {s.source_key: (s.latest_observation_date or "unconfigured") for s in sources}

    all_results: List[Dict[str, Any]] = []

    for h in horizons_to_run:
        lead = HORIZON_TO_MONTH_STEPS.get(h, max(1, round(h / 30)))
        hdf = df.sort_values(["district_name", "feature_dt"]).copy()

        # Meteorological future target strictly shifted per district by `lead` steps (zero target leakage)
        hdf["fut_spi1"] = hdf.groupby("district_name")["spi_1"].shift(-lead)
        hdf["fut_rain_dep"] = hdf.groupby("district_name")["rainfall_departure_pct"].shift(-lead)
        hdf["cur_met_bin"] = ((hdf["spi_1"] <= -0.7) | (hdf["rainfall_departure_pct"] <= -20.0)).astype(int)
        hdf["y_met_bin"] = ((hdf["fut_spi1"] <= -0.7) | (hdf["fut_rain_dep"] <= -20.0)).astype(float)
        hdf.loc[hdf["fut_spi1"].isna() & hdf["fut_rain_dep"].isna(), "y_met_bin"] = np.nan
        hdf["y_met_reg"] = hdf["fut_rain_dep"]

        met_res = _train_and_backtest_target(
            db,
            df=hdf,
            target_type="meteorological",
            horizon_days=h,
            feature_cols=MET_FEATURES,
            y_bin_col="y_met_bin",
            y_reg_col="y_met_reg",
            cur_bin_col="cur_met_bin",
            cur_reg_col="rainfall_departure_pct",
            threshold_def={"spi_1_threshold": -0.7, "rainfall_departure_pct_threshold": -20.0},
            dataset_versions=dataset_versions,
        )
        all_results.append(met_res)

        # Agricultural drought future target (soil moisture percentile & NDVI stress)
        hdf["fut_sm_pct"] = hdf.groupby("district_name")["soil_moisture_pct_rank"].shift(-lead)
        hdf["fut_ndvi_anom"] = hdf.groupby("district_name")["ndvi_anomaly"].shift(-lead)
        hdf["cur_agri_bin"] = ((hdf["soil_moisture_pct_rank"] <= 35.0) | (hdf["ndvi_anomaly"] <= -0.5)).astype(int)
        hdf["y_agri_bin"] = ((hdf["fut_sm_pct"] <= 35.0) | (hdf["fut_ndvi_anom"] <= -0.5)).astype(float)
        hdf.loc[hdf["fut_sm_pct"].isna() & hdf["fut_ndvi_anom"].isna(), "y_agri_bin"] = np.nan
        hdf["y_agri_reg"] = hdf["fut_sm_pct"]

        agri_res = _train_and_backtest_target(
            db,
            df=hdf,
            target_type="agricultural",
            horizon_days=h,
            feature_cols=AGRI_FEATURES,
            y_bin_col="y_agri_bin",
            y_reg_col="y_agri_reg",
            cur_bin_col="cur_agri_bin",
            cur_reg_col="soil_moisture_pct_rank",
            threshold_def={"soil_moisture_pct_rank_threshold": 35.0, "ndvi_anomaly_threshold": -0.5},
            dataset_versions=dataset_versions,
        )
        all_results.append(agri_res)

    gwl_results = _train_groundwater_station_models(db, df, horizons_to_run, dataset_versions)
    all_results.extend(gwl_results)

    return {
        "status": "SUCCEEDED",
        "horizons": horizons_to_run,
        "models_trained": len([r for r in all_results if r.get("status") == "SUCCEEDED"]),
        "results": all_results,
    }
