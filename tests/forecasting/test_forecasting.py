"""Forecasting and temporal leakage verification tests (7d, 1m, 6m)."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.ml.features.hydro_features import (
    FEATURE_COLUMNS,
    build_causal_features_for_station,
    compute_monthly_climatology,
)
from app.models.domain import ForecastRun, Station
from app.services.forecasting.forecaster import refresh_station_forecasts
from app.services.ingestion.pipeline import ingest_and_qc_batch


def test_no_future_leakage_in_causal_features():
    dates = pd.date_range("2025-01-01", periods=120, freq="D")
    df1 = pd.DataFrame({
        "station_id": "LEAK-TEST",
        "date": dates,
        "water_level_depth_m": np.linspace(10.0, 14.0, 120),
        "rainfall_mm": np.zeros(120),
        "temperature_c": np.full(120, 30.0),
        "evapotranspiration_mm": np.full(120, 4.5),
    })
    df2 = df1.copy()
    # Perturb future observations after index 60 drastically!
    df2.loc[61:, "water_level_depth_m"] = 45.0
    df2.loc[61:, "rainfall_mm"] = 120.0

    clim = compute_monthly_climatology(df1.iloc[:60])
    f1 = build_causal_features_for_station(df1, 7, clim, include_target=False)
    f2 = build_causal_features_for_station(df2, 7, clim, include_target=False)

    # All feature columns up to index 60 MUST be bit-for-bit identical regardless of future perturbation!
    pd.testing.assert_frame_equal(
        f1.loc[:60, FEATURE_COLUMNS],
        f2.loc[:60, FEATURE_COLUMNS],
    )


def test_all_three_horizons_refresh_and_exclude_spikes(temp_db_session):
    start = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
    rows = []
    for i in range(60):  # 15 days at 6h cadence
        ts = start + timedelta(hours=6 * i)
        val = 12.0 + 0.04 * i
        if i == 40:
            val = 38.0  # injected spike that MUST NOT distort forecast latest_valid_observation_m
        rows.append({
            "station_id": "NGP-FC-TEST",
            "timestamp": ts.isoformat(),
            "water_level_depth_m": round(val, 3),
            "rainfall_mm": 0.0,
            "temperature_c": 29.0,
        })

    ingest_and_qc_batch(temp_db_session, rows, source="pytest_fc", eval_now=start + timedelta(days=20))
    st = temp_db_session.execute(select(Station).where(Station.station_code == "NGP-FC-TEST")).scalar_one()
    fc = refresh_station_forecasts(temp_db_session, st, persist=True)

    assert fc["status"] == "OK"
    assert set(fc["horizons"].keys()) == {"7d", "1m", "6m"}
    for h_label, h_obj in fc["horizons"].items():
        assert len(h_obj["points"]) >= 7
        assert h_obj["latest_valid_observation_m"] < 20.0
        for pt in h_obj["points"]:
            assert pt["lower_bound_m"] <= pt["predicted_depth_m"] <= pt["upper_bound_m"]

    runs = temp_db_session.execute(select(ForecastRun).where(ForecastRun.station_id == st.id)).scalars().all()
    assert {r.horizon for r in runs} == {"7d", "1m", "6m"}
