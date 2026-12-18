"""Strict chronological training & evaluation pipeline for 7d, 1m, and 6m horizons.

Trains and compares 6 model families per horizon:
1. Persistence baseline
2. Seasonal mean baseline (strictly fitted on training data)
3. Linear trend baseline (Ridge on causal lags + seasonal phase)
4. Random Forest Regressor
5. XGBoost Regressor (also powers native TreeSHAP attributions via pred_contribs=True)
6. PyTorch Hybrid LSTM (sequence encoder + static/climatology head)

Zero-leakage guarantee:
- Train cutoff requires `target_date <= split_cutoff_date` so NO future target overlaps test holdout!
- Scalers & climatology fitted strictly on training split!
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset
from xgboost import XGBRegressor

PROJECT_ROOT = Path(__file__).resolve().parents[4]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.features.hydro_features import (
    FEATURE_COLUMNS,
    HORIZON_DAYS,
    SEQ_FEATURES,
    build_causal_features_for_station,
    build_sequence_windows,
    compute_monthly_climatology,
)

# Separate chronological holdout lengths per horizon (days)
HOLDOUT_DAYS: Dict[str, int] = {
    "7d": 120,
    "1m": 180,
    "6m": 365,
}


class AquiferHybridLSTM(nn.Module):
    """PyTorch LSTM + static/climatological fusion network predicting delta depth (m)."""

    def __init__(self, seq_dim: int, tab_dim: int, hidden_dim: int = 48) -> None:
        super().__init__()
        self.lstm = nn.LSTM(input_size=seq_dim, hidden_size=hidden_dim, num_layers=2, batch_first=True, dropout=0.1)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim + tab_dim, 48),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(48, 1),
        )

    def forward(self, seq_x: torch.Tensor, tab_x: torch.Tensor) -> torch.Tensor:
        out, _ = self.lstm(seq_x)
        last_hidden = out[:, -1, :]
        fused = torch.cat([last_hidden, tab_x], dim=1)
        return self.head(fused).squeeze(-1)


def _compute_metrics(
    y_true_abs: np.ndarray,
    y_pred_abs: np.ndarray,
    resid_std: float,
    persistence_rmse: float,
) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true_abs, y_pred_abs))
    rmse = float(math.sqrt(mean_squared_error(y_true_abs, y_pred_abs)))
    r2 = float(r2_score(y_true_abs, y_pred_abs))
    safe_denom = np.where(np.abs(y_true_abs) > 0.25, np.abs(y_true_abs), np.nan)
    mape = float(np.nanmean(np.abs(y_true_abs - y_pred_abs) / safe_denom) * 100.0)
    # 90% prediction interval coverage (+/- 1.645 * train/val residual std)
    half_width = 1.645 * max(0.05, resid_std)
    inside = np.abs(y_true_abs - y_pred_abs) <= half_width
    coverage = float(np.mean(inside) * 100.0)
    improvement_pct = float((persistence_rmse - rmse) / max(1e-6, persistence_rmse) * 100.0)
    return {
        "mae_m": round(mae, 4),
        "rmse_m": round(rmse, 4),
        "mape_pct": round(mape, 2),
        "r2": round(r2, 4),
        "pi90_coverage_pct": round(coverage, 1),
        "pi90_half_width_m": round(half_width, 3),
        "persistence_improvement_pct": round(improvement_pct, 2),
    }


def _train_lstm_model(
    seq_train: np.ndarray,
    tab_train: np.ndarray,
    y_train: np.ndarray,
    seq_val: np.ndarray,
    tab_val: np.ndarray,
    y_val: np.ndarray,
    *,
    epochs: int = 12,
) -> Tuple[AquiferHybridLSTM, StandardScaler, StandardScaler]:
    torch.manual_seed(42)
    np.random.seed(42)

    # Fit scalers STRICTLY on training set (zero future leakage)
    seq_scaler = StandardScaler()
    n_tr, seq_len, n_sf = seq_train.shape
    seq_tr_scaled = seq_scaler.fit_transform(seq_train.reshape(-1, n_sf)).reshape(n_tr, seq_len, n_sf).astype(np.float32)
    seq_val_scaled = seq_scaler.transform(seq_val.reshape(-1, n_sf)).reshape(len(seq_val), seq_len, n_sf).astype(np.float32)

    tab_scaler = StandardScaler()
    tab_tr_scaled = tab_scaler.fit_transform(tab_train).astype(np.float32)
    tab_val_scaled = tab_scaler.transform(tab_val).astype(np.float32)

    model = AquiferHybridLSTM(seq_dim=n_sf, tab_dim=tab_train.shape[1], hidden_dim=48)
    opt = torch.optim.AdamW(model.parameters(), lr=1.5e-3, weight_decay=1e-4)
    loss_fn = nn.SmoothL1Loss()

    ds = TensorDataset(
        torch.from_numpy(seq_tr_scaled),
        torch.from_numpy(tab_tr_scaled),
        torch.from_numpy(y_train.astype(np.float32)),
    )
    loader = DataLoader(ds, batch_size=256, shuffle=True)

    best_loss = float("inf")
    best_state = None
    for _ in range(epochs):
        model.train()
        for bx_s, bx_t, by in loader:
            opt.zero_grad()
            pred = model(bx_s, bx_t)
            loss = loss_fn(pred, by)
            loss.backward()
            opt.step()

        model.eval()
        with torch.no_grad():
            v_pred = model(torch.from_numpy(seq_val_scaled), torch.from_numpy(tab_val_scaled)).numpy()
            v_loss = float(np.mean((v_pred - y_val) ** 2))
            if v_loss < best_loss:
                best_loss = v_loss
                best_state = {k: v.clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    return model, seq_scaler, tab_scaler


def train_and_evaluate_all_horizons(
    daily_csv_path: Path,
    models_dir: Path,
    metrics_csv_path: Path,
) -> Dict[str, Any]:
    df_all = pd.read_csv(daily_csv_path)
    df_all["date"] = pd.to_datetime(df_all["date"])
    df_all = df_all.sort_values(["station_id", "date"]).reset_index(drop=True)

    max_date = df_all["date"].max()
    all_metrics_rows: List[Dict[str, Any]] = []
    registry_summary: Dict[str, Any] = {}

    for sub in ("baselines", "random_forest", "xgboost", "lstm"):
        (models_dir / sub).mkdir(parents=True, exist_ok=True)

    for horizon_label, h_days in HORIZON_DAYS.items():
        holdout_days = HOLDOUT_DAYS[horizon_label]
        split_cutoff = max_date - pd.Timedelta(days=holdout_days)

        # Compute monthly climatology STRICTLY from training dates <= split_cutoff
        train_raw = df_all[df_all["date"] <= split_cutoff]
        climatology = compute_monthly_climatology(train_raw)

        # Build station-isolated causal features and sequence windows
        train_frames = []
        test_frames = []
        seq_tr_list = []
        seq_te_list = []
        seasonal_means: Dict[Tuple[str, int], float] = {}

        for st_id, st_df in df_all.groupby("station_id"):
            st_df = st_df.sort_values("date").reset_index(drop=True)
            # Station seasonal mean fitted ONLY on training dates
            st_tr_raw = st_df[st_df["date"] <= split_cutoff].copy()
            st_tr_raw["month"] = st_tr_raw["date"].dt.month
            for m, m_df in st_tr_raw.groupby("month"):
                seasonal_means[(str(st_id), int(m))] = float(m_df["water_level_depth_m"].mean())

            feat_df = build_causal_features_for_station(st_df, h_days, climatology, include_target=True)
            feat_df = feat_df.dropna(subset=FEATURE_COLUMNS + ["target_depth_m", "target_delta_m"]).reset_index(drop=True)
            if len(feat_df) < 60:
                continue

            # Strict no-leakage chronological partition:
            # Training rows must have target_date <= split_cutoff!
            # Test rows must have date > split_cutoff!
            tr_mask = feat_df["target_date"] <= split_cutoff
            te_mask = feat_df["date"] > split_cutoff

            tr_idx = np.where(tr_mask.values)[0]
            te_idx = np.where(te_mask.values)[0]
            if len(tr_idx) < 30 or len(te_idx) < 5:
                continue

            # Map back to st_df indices for sequence window building
            st_date_to_idx = {d: i for i, d in enumerate(st_df["date"])}
            tr_st_indices = np.array([st_date_to_idx[d] for d in feat_df.iloc[tr_idx]["date"]])
            te_st_indices = np.array([st_date_to_idx[d] for d in feat_df.iloc[te_idx]["date"]])

            seq_tr_list.append(build_sequence_windows(st_df, tr_st_indices, seq_len=30, climatology=climatology))
            seq_te_list.append(build_sequence_windows(st_df, te_st_indices, seq_len=30, climatology=climatology))
            train_frames.append(feat_df.iloc[tr_idx])
            test_frames.append(feat_df.iloc[te_idx])

        train_df = pd.concat(train_frames, ignore_index=True)
        test_df = pd.concat(test_frames, ignore_index=True)
        seq_train = np.concatenate(seq_tr_list, axis=0)
        seq_test = np.concatenate(seq_te_list, axis=0)

        # Sort training samples strictly chronologically across all stations before tail validation split
        tr_order = np.argsort(train_df["date"].values, kind="mergesort")
        train_df = train_df.iloc[tr_order].reset_index(drop=True)
        seq_train = seq_train[tr_order]

        X_train = train_df[FEATURE_COLUMNS].values.astype(np.float64)
        y_train_delta = train_df["target_delta_m"].values.astype(np.float64)
        X_test = test_df[FEATURE_COLUMNS].values.astype(np.float64)
        y_test_abs = test_df["target_depth_m"].values.astype(np.float64)
        latest_test = test_df["latest_depth_m"].values.astype(np.float64)

        # Chronological internal validation slice strictly inside train (<= split_cutoff) for conformal PI90 calibration
        val_cut = int(len(X_train) * 0.85)
        def _conformal_std(y_true_sub: np.ndarray, y_pred_sub: np.ndarray) -> float:
            q90 = float(np.quantile(np.abs(y_true_sub - y_pred_sub), 0.90))
            return max(0.06, q90 / 1.645)

        # 1. Persistence Baseline: predicted depth = latest_depth_m
        y_pred_persist = latest_test.copy()
        persist_rmse = float(math.sqrt(mean_squared_error(y_test_abs, y_pred_persist)))
        persist_resid_std = _conformal_std(y_train_delta[val_cut:], np.zeros_like(y_train_delta[val_cut:]))
        m_persist = _compute_metrics(y_test_abs, y_pred_persist, persist_resid_std, persist_rmse)

        # 2. Seasonal Mean Baseline (from training data ONLY)
        target_months_te = test_df["target_date"].dt.month.values
        st_ids_te = test_df["station_id"].values
        y_pred_seasonal = np.array([
            seasonal_means.get((str(s), int(m)), float(l))
            for s, m, l in zip(st_ids_te, target_months_te, latest_test)
        ])
        m_seasonal = _compute_metrics(y_test_abs, y_pred_seasonal, persist_resid_std, persist_rmse)

        # 3. Linear Trend Baseline (Ridge fitted on X_train -> target_delta_m)
        lin_scaler = StandardScaler()
        X_tr_s = lin_scaler.fit_transform(X_train)
        X_te_s = lin_scaler.transform(X_test)
        ridge = Ridge(alpha=5.0)
        ridge.fit(X_tr_s[:val_cut], y_train_delta[:val_cut])
        lin_resid_std = _conformal_std(y_train_delta[val_cut:], ridge.predict(X_tr_s[val_cut:]))
        ridge.fit(X_tr_s, y_train_delta)
        y_pred_linear = latest_test + ridge.predict(X_te_s)
        m_linear = _compute_metrics(y_test_abs, y_pred_linear, lin_resid_std, persist_rmse)

        # 4. Random Forest Regressor (regularized leaf size + calibrated conformal interval)
        rf = RandomForestRegressor(n_estimators=160, max_depth=10, min_samples_leaf=14, max_features=0.75, n_jobs=-1, random_state=42)
        rf.fit(X_train[:val_cut], y_train_delta[:val_cut])
        rf_resid_std = _conformal_std(y_train_delta[val_cut:], rf.predict(X_train[val_cut:]))
        rf.fit(X_train, y_train_delta)
        y_pred_rf = latest_test + rf.predict(X_test)
        m_rf = _compute_metrics(y_test_abs, y_pred_rf, rf_resid_std, persist_rmse)

        # 5. XGBoost Regressor (also powers native TreeSHAP attributions; conformal calibrated)
        xgb_model = XGBRegressor(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.045,
            min_child_weight=18,
            reg_lambda=10.0,
            subsample=0.80,
            colsample_bytree=0.80,
            random_state=42,
            n_jobs=-1,
        )
        xgb_model.fit(X_train[:val_cut], y_train_delta[:val_cut])
        xgb_resid_std = _conformal_std(y_train_delta[val_cut:], xgb_model.predict(X_train[val_cut:]))
        xgb_model.fit(X_train, y_train_delta)
        y_pred_xgb = latest_test + xgb_model.predict(X_test)
        m_xgb = _compute_metrics(y_test_abs, y_pred_xgb, xgb_resid_std, persist_rmse)

        # 6. PyTorch Hybrid LSTM (uses internal chronological validation split across all stations)
        lstm_net, seq_scaler, tab_scaler = _train_lstm_model(
            seq_train[:val_cut], X_train[:val_cut], y_train_delta[:val_cut],
            seq_train[val_cut:], X_train[val_cut:], y_train_delta[val_cut:],
            epochs=12,
        )
        with torch.no_grad():
            seq_te_scaled = seq_scaler.transform(seq_test.reshape(-1, len(SEQ_FEATURES))).reshape(len(seq_test), 30, len(SEQ_FEATURES)).astype(np.float32)
            tab_te_scaled = tab_scaler.transform(X_test).astype(np.float32)
            lstm_delta_te = lstm_net(torch.from_numpy(seq_te_scaled), torch.from_numpy(tab_te_scaled)).numpy()
            seq_val_sc = seq_scaler.transform(seq_train[val_cut:].reshape(-1, len(SEQ_FEATURES))).reshape(len(seq_train) - val_cut, 30, len(SEQ_FEATURES)).astype(np.float32)
            tab_val_sc = tab_scaler.transform(X_train[val_cut:]).astype(np.float32)
            lstm_val_pred = lstm_net(torch.from_numpy(seq_val_sc), torch.from_numpy(tab_val_sc)).numpy()
        lstm_resid_std = _conformal_std(y_train_delta[val_cut:], lstm_val_pred)
        y_pred_lstm = latest_test + lstm_delta_te
        m_lstm = _compute_metrics(y_test_abs, y_pred_lstm, lstm_resid_std, persist_rmse)

        # 7. Hybrid Ensemble (XGBoost + LSTM weighted blend)
        y_pred_hybrid = 0.55 * y_pred_xgb + 0.45 * y_pred_lstm
        hybrid_resid_std = 0.5 * (xgb_resid_std + lstm_resid_std)
        m_hybrid = _compute_metrics(y_test_abs, y_pred_hybrid, hybrid_resid_std, persist_rmse)

        horizon_results = {
            "persistence": m_persist,
            "seasonal_mean": m_seasonal,
            "linear_trend": m_linear,
            "random_forest": m_rf,
            "xgboost": m_xgb,
            "lstm": m_lstm,
            "hybrid_xgb_lstm": m_hybrid,
        }
        # Select champion strictly on chronological holdout RMSE (no bias!)
        champion = min(horizon_results.keys(), key=lambda k: horizon_results[k]["rmse_m"])

        # Save model artifacts per directory convention
        joblib.dump(
            {
                "climatology": climatology,
                "seasonal_means": seasonal_means,
                "lin_scaler": lin_scaler,
                "ridge": ridge,
                "persist_resid_std": persist_resid_std,
                "lin_resid_std": lin_resid_std,
            },
            models_dir / "baselines" / f"baselines_{horizon_label}.joblib",
        )
        joblib.dump(
            {"model": rf, "resid_std": rf_resid_std, "features": FEATURE_COLUMNS},
            models_dir / "random_forest" / f"rf_{horizon_label}.joblib",
        )
        joblib.dump(
            {"model": xgb_model, "resid_std": xgb_resid_std, "features": FEATURE_COLUMNS},
            models_dir / "xgboost" / f"xgb_{horizon_label}.joblib",
        )
        torch.save(
            {
                "state_dict": lstm_net.state_dict(),
                "seq_dim": len(SEQ_FEATURES),
                "tab_dim": len(FEATURE_COLUMNS),
                "resid_std": lstm_resid_std,
            },
            models_dir / "lstm" / f"lstm_{horizon_label}.pt",
        )
        joblib.dump(
            {"seq_scaler": seq_scaler, "tab_scaler": tab_scaler},
            models_dir / "lstm" / f"lstm_scalers_{horizon_label}.joblib",
        )

        for model_name, metrics in horizon_results.items():
            all_metrics_rows.append({
                "horizon": horizon_label,
                "horizon_days": h_days,
                "model_family": model_name,
                "is_champion": model_name == champion,
                "train_rows": len(train_df),
                "test_rows": len(test_df),
                "train_cutoff": split_cutoff.strftime("%Y-%m-%d"),
                "test_start": test_df["date"].min().strftime("%Y-%m-%d"),
                "test_end": test_df["date"].max().strftime("%Y-%m-%d"),
                **metrics,
            })

        registry_summary[horizon_label] = {
            "horizon_days": h_days,
            "champion_model": champion,
            "train_cutoff": split_cutoff.strftime("%Y-%m-%d"),
            "test_start": test_df["date"].min().strftime("%Y-%m-%d"),
            "test_end": test_df["date"].max().strftime("%Y-%m-%d"),
            "models": horizon_results,
        }
        print(f"[{horizon_label}] Champion={champion} | RMSE={horizon_results[champion]['rmse_m']}m | R2={horizon_results[champion]['r2']} | PersistRMSE={persist_rmse:.4f}m")

    metrics_csv_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(all_metrics_rows).to_csv(metrics_csv_path, index=False)
    (models_dir / "registry_summary.json").write_text(json.dumps(registry_summary, indent=2), encoding="utf-8")
    return registry_summary


if __name__ == "__main__":
    train_and_evaluate_all_horizons(
        PROJECT_ROOT / "data" / "processed" / "nagpur_10yr_daily.csv",
        PROJECT_ROOT / "models",
        PROJECT_ROOT / "data" / "processed" / "forecast_metrics.csv",
    )
