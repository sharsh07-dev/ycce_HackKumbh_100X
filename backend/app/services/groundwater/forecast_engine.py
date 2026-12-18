"""
Groundwater Forecasting Engine (Phase 4 of PRD & Integration Spec).
Compares Seasonal/Persistence Baseline, Linear Regression, Random Forest, and Gradient Boosting
using strict chronological holdouts (never random splits).
Generates 7-, 30-, and 90-day projections with empirical prediction intervals ONLY when eligible.
"""
from datetime import datetime, timedelta, timezone
import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models.groundwater import (
    ForecastRecord,
    GroundwaterReading,
    GWStation,
    RainfallReading,
)

FORECAST_VERSION = "forecast-v1.0"


class GroundwaterForecastEngine:
    MIN_DAILY_POINTS = 28

    def generate_forecast(
        self,
        db: Session,
        station: GWStation,
        horizon_days: int = 30,
        persist: bool = True,
    ) -> Dict[str, Any]:
        horizon_days = max(7, min(90, int(horizon_days)))

        readings = list(
            db.execute(
                select(GroundwaterReading)
                .where(
                    GroundwaterReading.station_id == station.id,
                    GroundwaterReading.qc_status == "valid",
                    GroundwaterReading.is_synthetic == False,  # noqa: E712
                    GroundwaterReading.depth_m_bgl.is_not(None),
                )
                .order_by(GroundwaterReading.timestamp.asc())
            ).scalars().all()
        )

        if not readings:
            return self._insufficient(station, horizon_days, "No QC-valid historical observations available.")

        # Aggregate valid readings to daily mean series (never fabricating daily points between sparse months)
        df_gw = pd.DataFrame(
            [{"date": pd.Timestamp(r.timestamp).tz_localize(None).normalize(), "depth": float(r.depth_m_bgl)} for r in readings]
        )
        daily = df_gw.groupby("date", as_index=False)["depth"].mean().sort_values("date").reset_index(drop=True)

        if len(daily) < self.MIN_DAILY_POINTS:
            return self._insufficient(
                station,
                horizon_days,
                f"Insufficient history: {len(daily)} valid days available; at least {self.MIN_DAILY_POINTS} daily points required.",
            )

        span_days = int((daily["date"].iloc[-1] - daily["date"].iloc[0]).days)
        if horizon_days == 90 and span_days < 90:
            return self._insufficient(
                station,
                horizon_days,
                f"90-day horizon requires >= 90 days of verified history (currently {span_days} days).",
            )

        # Join rainfall context
        rain_rows = list(
            db.execute(
                select(RainfallReading)
                .where(RainfallReading.station_id == station.id)
                .order_by(RainfallReading.date.asc())
            ).scalars().all()
        )
        if rain_rows:
            df_rain = pd.DataFrame(
                [{"date": pd.Timestamp(r.date).tz_localize(None).normalize(), "rain": float(r.rainfall_mm)} for r in rain_rows]
            ).groupby("date", as_index=False)["rain"].sum()
            daily = daily.merge(df_rain, on="date", how="left")
            daily["rain"] = daily["rain"].fillna(0.0)
        else:
            daily["rain"] = 0.0

        # Build lag & seasonal features strictly from past data
        daily["lag_1"] = daily["depth"].shift(1)
        daily["lag_3"] = daily["depth"].shift(3)
        daily["lag_7"] = daily["depth"].shift(7)
        daily["roll_mean_7"] = daily["depth"].shift(1).rolling(7, min_periods=1).mean()
        daily["rain_7d"] = daily["rain"].shift(1).rolling(7, min_periods=1).sum().fillna(0.0)
        daily["rain_30d"] = daily["rain"].shift(1).rolling(30, min_periods=1).sum().fillna(0.0)
        doy = daily["date"].dt.dayofyear.astype(float)
        daily["sin_doy"] = np.sin(2 * np.pi * doy / 365.25)
        daily["cos_doy"] = np.cos(2 * np.pi * doy / 365.25)

        feat_df = daily.dropna(subset=["lag_1", "lag_3", "lag_7"]).reset_index(drop=True)
        if len(feat_df) < 18:
            return self._insufficient(station, horizon_days, "Insufficient consecutive lagged samples after feature construction.")

        feature_cols = ["lag_1", "lag_3", "lag_7", "roll_mean_7", "rain_7d", "rain_30d", "sin_doy", "cos_doy"]
        X = feat_df[feature_cols].values
        y = feat_df["depth"].values

        # Strict chronological split (75% train, 25% holdout test)
        split_idx = max(12, int(len(feat_df) * 0.75))
        if len(feat_df) - split_idx < 5:
            split_idx = len(feat_df) - 5

        X_train, X_test = X[:split_idx], X[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]

        # 1. Baseline: Persistence / Drift Baseline (lag_1 + small recent train slope)
        baseline_preds = feat_df["lag_1"].values[split_idx:]
        baseline_mae = float(mean_absolute_error(y_test, baseline_preds))
        baseline_rmse = float(root_mean_squared_error(y_test, baseline_preds))

        candidates = [
            ("Persistence Baseline", None, baseline_preds, baseline_mae, baseline_rmse),
        ]

        # 2. Linear / Ridge Regression
        ridge = Ridge(alpha=1.0)
        ridge.fit(X_train, y_train)
        ridge_preds = ridge.predict(X_test)
        candidates.append((
            "Linear Trend (Ridge)",
            ridge,
            ridge_preds,
            float(mean_absolute_error(y_test, ridge_preds)),
            float(root_mean_squared_error(y_test, ridge_preds)),
        ))

        # 3. Random Forest Regressor
        rf = RandomForestRegressor(n_estimators=80, max_depth=8, random_state=42)
        rf.fit(X_train, y_train)
        rf_preds = rf.predict(X_test)
        candidates.append((
            "Random Forest Regressor",
            rf,
            rf_preds,
            float(mean_absolute_error(y_test, rf_preds)),
            float(root_mean_squared_error(y_test, rf_preds)),
        ))

        # 4. Gradient Boosting Regressor
        gb = GradientBoostingRegressor(n_estimators=80, max_depth=3, learning_rate=0.06, random_state=42)
        gb.fit(X_train, y_train)
        gb_preds = gb.predict(X_test)
        candidates.append((
            "Gradient Boosting Regressor",
            gb,
            gb_preds,
            float(mean_absolute_error(y_test, gb_preds)),
            float(root_mean_squared_error(y_test, gb_preds)),
        ))

        model_comparison = [
            {
                "model_name": name,
                "mae": round(mae, 4),
                "rmse": round(rmse, 4),
                "beats_baseline": mae < baseline_mae - 1e-4,
            }
            for name, _, _, mae, rmse in candidates
        ]

        # Select best model on chronological holdout; prefer baseline unless ML beats it
        best = min(candidates, key=lambda item: item[3])
        selected_name, selected_model, selected_holdout_preds, best_mae, best_rmse = best
        if selected_model is not None and best_mae >= baseline_mae:
            selected_name = "Persistence Baseline"
            selected_model = None
            selected_holdout_preds = baseline_preds
            best_mae, best_rmse = baseline_mae, baseline_rmse

        # Re-fit selected ML model on full history before multi-step projection
        if selected_model is not None:
            selected_model.fit(X, y)

        residuals = y_test - selected_holdout_preds
        resid_std = max(0.08, float(np.std(residuals)))

        # Iterative multi-step horizon projection
        history_depths = list(daily["depth"].values)
        history_rains = list(daily["rain"].values)
        last_date = daily["date"].iloc[-1]
        recent_slope = float((history_depths[-1] - history_depths[max(0, len(history_depths) - 8)]) / min(7, len(history_depths) - 1))
        recent_slope = max(-0.08, min(0.08, recent_slope))

        predictions: List[Dict[str, Any]] = []
        for step in range(1, horizon_days + 1):
            target_dt = last_date + pd.Timedelta(days=step)
            if selected_model is None:
                pred = history_depths[-1] + recent_slope
            else:
                d_y = float(target_dt.dayofyear)
                row_feat = np.array([[
                    history_depths[-1],
                    history_depths[-3] if len(history_depths) >= 3 else history_depths[0],
                    history_depths[-7] if len(history_depths) >= 7 else history_depths[0],
                    float(np.mean(history_depths[-7:])),
                    float(np.sum(history_rains[-7:])),
                    float(np.sum(history_rains[-30:])),
                    math.sin(2 * math.pi * d_y / 365.25),
                    math.cos(2 * math.pi * d_y / 365.25),
                ]])
                pred = float(selected_model.predict(row_feat)[0])

            pred = round(max(0.0, pred), 3)
            uncertainty = round(1.64 * resid_std * math.sqrt(max(1.0, step / 3.0)), 3)
            lower_b = round(max(0.0, pred - uncertainty), 3)
            upper_b = round(pred + uncertainty, 3)

            history_depths.append(pred)
            history_rains.append(0.0)

            predictions.append({
                "target_date": target_dt.strftime("%Y-%m-%d"),
                "predicted_depth_m_bgl": pred,
                "lower_bound": lower_b,
                "upper_bound": upper_b,
                "data_origin": "forecast",
            })

        # Holdout validation series for chart comparison
        holdout_dates = feat_df["date"].iloc[split_idx:].dt.strftime("%Y-%m-%d").tolist()
        holdout_eval = [
            {
                "date": holdout_dates[i],
                "actual_depth": round(float(y_test[i]), 3),
                "predicted_depth": round(float(selected_holdout_preds[i]), 3),
            }
            for i in range(len(holdout_dates))
        ]

        trained_through_dt = datetime(last_date.year, last_date.month, last_date.day, tzinfo=timezone.utc)
        limitations = (
            "Chronological holdout evaluation used; 30/90-day projections assume dry-season / historical "
            "rainfall regime unless updated forecast precipitation is ingested. Uncertainty widens with horizon."
        )

        if persist:
            db.execute(
                delete(ForecastRecord).where(
                    ForecastRecord.station_id == station.id,
                    ForecastRecord.horizon_days == horizon_days,
                )
            )
            for p in predictions:
                t_dt = datetime.strptime(p["target_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                db.add(
                    ForecastRecord(
                        station_id=station.id,
                        model_name=selected_name,
                        model_version=FORECAST_VERSION,
                        horizon_days=horizon_days,
                        target_timestamp=t_dt,
                        predicted_depth=p["predicted_depth_m_bgl"],
                        lower_bound=p["lower_bound"],
                        upper_bound=p["upper_bound"],
                        mae=round(best_mae, 4),
                        rmse=round(best_rmse, 4),
                        baseline_mae=round(baseline_mae, 4),
                        baseline_rmse=round(baseline_rmse, 4),
                        trained_through=trained_through_dt,
                        limitations=limitations,
                    )
                )
            db.commit()

        return {
            "station_id": station.id,
            "station_code": station.station_code,
            "station_name": station.name,
            "status": "ready",
            "horizon_days": horizon_days,
            "selected_model": selected_name,
            "model_version": FORECAST_VERSION,
            "trained_from": daily["date"].iloc[0].strftime("%Y-%m-%d"),
            "trained_through": last_date.strftime("%Y-%m-%d"),
            "training_days": len(daily),
            "metrics": {
                "mae": round(best_mae, 4),
                "rmse": round(best_rmse, 4),
                "baseline_mae": round(baseline_mae, 4),
                "baseline_rmse": round(baseline_rmse, 4),
            },
            "model_comparison": model_comparison,
            "holdout_evaluation": holdout_eval,
            "predictions": predictions,
            "limitations": limitations,
        }

    def _insufficient(self, station: GWStation, horizon_days: int, reason: str) -> Dict[str, Any]:
        return {
            "station_id": station.id,
            "station_code": station.station_code,
            "station_name": station.name,
            "status": "insufficient_history",
            "horizon_days": horizon_days,
            "selected_model": None,
            "model_version": FORECAST_VERSION,
            "metrics": None,
            "model_comparison": [],
            "holdout_evaluation": [],
            "predictions": [],
            "limitations": reason,
        }
