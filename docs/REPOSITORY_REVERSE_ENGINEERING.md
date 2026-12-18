# Repository Reverse Engineering & Consolidation Analysis

**Project:** AquaSentinel AI — Real-Time Groundwater Intelligence and Crisis Decision OS (HackKumbh 2026 · SDG-04)  
**Audit Date:** 2026-12-18  
**Methodology:** All six reference repositories were cloned/inspected directly from GitHub into an isolated scratch inspection directory, and existing test suites were executed locally against the target Python 3.14 environment where dependencies permitted.

---

## 1. Executive Summary Matrix

| Repository | Primary Focus | Tech Stack | Tests Run Locally | Primary Reusable Assets | Critical Limitations / Gaps vs SDG-04 |
|---|---|---|---|---|---|
| `nikhilgowda4568/DWLR_SIH_26` | DWLR hardware telemetry monitoring & vendor maintenance | Python 3.12+, FastAPI, Pydantic v2, in-memory repo, Vanilla JS + Leaflet | **87 passed** (4.07s) | CGWB/WIMS payload alias adapter, sentinel value filter, 12-type anomaly taxonomy, 7-factor station health, alert dedup keys, 7-state incident lifecycle, fault scenario generator | In-memory storage only (no Postgres/TimescaleDB); no ML forecasting (7d/1m/6m); no separation of `SensorFaultAssessment` vs `AquiferDepletionAssessment`; no Hampel/MAD/drift separation; no recharge/extraction analytics; no policy RAG or RBAC |
| `Debddj/JalDrishti` | Groundwater risk classification & linear trend advisory | Python 3.11+, FastAPI, SQLAlchemy async, Postgres/SQLite, Celery/Redis, React 19 + TS | **30 passed, 1 failed** (Redis connection error on batch test) | Dual-mode CGWB classification (Stage of Development % + depth proxy), CGWB 2023 Nagpur block benchmarks (`stage_of_development.json`), date-span calibrated trend confidence, Redis/Celery socket-probe fallback, deterministic advisory fallback | Linear trend regression only (`np.polyfit` deg 1) — no XGBoost/RF/LSTM or 7d/1m/6m holdout metrics; no sensor fault QC (only trusts `quality_flag`); no policy RAG or Bhashini alerts; no officer field-ticket closure loop |
| `kit25csbskavinsathyas-bit/smart-groundwater-dss` | Multi-factor risk, priority ranking & What-If simulation | Python, FastAPI, MySQL (`mysql-connector-python`), scikit-learn, React + Leaflet | **4 collection errors** (`mysql.connector` missing) | Station-isolated lag/rolling feature pattern, recursive 7-day forecast pattern, multi-factor risk & criticality scoring, bounded What-If policy simulation math | **Future leakage in `anomaly_detection.py`** (computes station-wide `q1`/`q3` over the full dataset before chronological loop) and **`.bfill()` leakage in `data_processor.py`**; hardcoded Tamil Nadu bounds (`LAT_BOUNDS=(8,14)`, `expected_daily_rain=3.5`); RF vs GBR only (no LSTM, no 1m/6m horizons); MySQL coupling without migrations |
| `mehak2006/JalStar` | Univariate LSTM groundwater forecasting & subscriber alerts | Python, FastAPI, TensorFlow/Keras, MongoDB + SQLite, Node.js, React | Not run (requires TensorFlow + MongoDB Atlas) | Clean separation between raw & processed ingestion (`clean.py`), sequence-based recursive forecasting concept | **Severe leakage & scaling mismatch**: `preprocess.py` uses `center=True` rolling median + full-series `mad` + full-series `MinMaxScaler`, while `forecast.py` re-fits a new scaler on query slice and inverts with the `DWLR_01` saved scaler; TensorFlow dependency fails cleanly on Python 3.14; univariate only |
| `abhishekredstar/aquaindex-dwlr-groundwater` | Client-side DWLR availability & WTF recharge explorer | React 19, Vite, Tailwind 4, Leaflet, Recharts (SPA only) | N/A (static SPA) | Water-Table Fluctuation (WTF) recharge equation (`R = sum(dh * Sy * 1000)` for `dh > 0.008 m`), aquifer-specific yield priors (Deccan basalt `Sy=0.02`, Nagpur Kamptee), extraction cut screening math | Pure frontend SPA with seeded PRNG (`mulberry32`) data; no backend, database, real telemetry ingestion, sensor QC, forecasting models, policy RAG, or governance workflow |
| `surajgharde/JalNetra` | Satellite water-quality anomaly detection (Sentinel-2) | Python 3.11-3.12, FastAPI, Celery, Postgres + PostGIS + TimescaleDB, ReportLab, React 18 | **26 collection errors** (`geoalchemy2`/`geopandas` missing) | Production modular monolith layout, circular DOY median/MAD (`1.4826 * MAD`) + `sigma_floor`, historical IsolationForest with explicit `imputed` tracking, additive signed contributions, Nagpur OSM water bodies GeoJSON (`nagpur_water_bodies.geojson`), ReportLab + matplotlib PDF brief architecture, constant-time auth checks | **Domain mismatch**: water-quality optical indices (NDTI/NDCI/FAI) must NOT be reused for groundwater depletion; requires heavy GDAL/rasterio/GEE stack and `<3.13` Python constraint |

---

## 2. Detailed Repository-by-Repository Findings

### 2.1 `nikhilgowda4568/DWLR_SIH_26`
- **Inspected files:** `README.md`, `requirements.txt`, `app/anomaly/detector.py`, `app/services/validation_service.py`, `app/services/health_service.py`, `app/alerts/alert_engine.py`, `app/services/maintenance_service.py`, `app/prediction/predictor.py`, `app/schemas/telemetry.py`, `app/simulation/scenarios.py`, `app/utils/constants.py`.
- **Implemented vs Planned:** Fully implemented FastAPI + in-memory repository backend (`87 passed` unit/API tests) with Leaflet UI. Uses synthetic scenarios (`ScenarioGenerator`) for all station telemetry; explicitly states no real CGWB feed access.
- **Technical Strengths:**
  - `TelemetryInputSchema.adapt_cgwb_wims_payload` cleanly maps field aliases (`station_code`/`station_id`/`deviceId`, `water_depth`/`depth_mbgl`/`waterLevel`, `batt_volt`, `csq`).
  - `ValidationService` rejects `NaN`/`Inf`, hardware sentinels (`{-999, -9999, 999, 9999}`), future timestamps beyond drift tolerance, and out-of-range values.
  - `AlertEngine` prevents alert storms using deterministic `dedup_key` (`f"{dwlr_id}:{anomaly_type}"`) and detects spatiotemporal district outages.
  - `MaintenanceService` enforces a formal state transition graph (`DETECTED -> ASSIGNED -> ACCEPTED -> IN_PROGRESS -> RESOLVED -> VERIFIED -> CLOSED`).
- **Defects & Limitations for SDG-04:**
  - Stores everything in an in-memory dictionary (`InMemoryRepository`); nothing persists across restarts.
  - `HybridAnomalyDetector` mixes hardware faults (`BATTERY_ANOMALY`, `STUCK_SENSOR`) and hydrological signals (`SUDDEN_CHANGE`, `HISTORICAL_BASELINE_DEVIATION`) in one flat `Anomaly` list rather than decoupling `SensorFaultAssessment` from `AquiferDepletionAssessment`.
  - Lacks Hampel filter, Page-Hinkley/CUSUM drift detection, Isolation Forest, or causal rolling MAD.
  - `TrendPredictor` forecasts battery depletion voltage, not groundwater levels.

### 2.2 `Debddj/JalDrishti`
- **Inspected files:** `README.md`, `LICENSE`, `server/pyproject.toml`, `server/app/core/constants.py`, `server/app/services/classification/classifier.py`, `server/app/services/forecasting/trend.py`, `server/app/services/advisory/gemini_advisor.py`, `server/app/api/routes/telemetry.py`, `data/raw/cgwb/stage_of_development.json`, `data/scripts/generate_sample_data.py`, `data/scripts/README.md`.
- **Implemented vs Planned:** Backend (`30 passed, 1 failed`) and React/Expo clients implemented. `test_telemetry_batch_ingest` failed during local test execution due to socket/connection setup in test fixture when Redis/Postgres were absent, though `telemetry.py` itself implements `_is_celery_broker_online()` (0.1s socket probe with direct async fallback).
- **Licensing & Attribution:** MIT License (`Copyright (c) 2025 JalDrishti Team`).
- **Technical Strengths:**
  - Statutory CGWB classification (`Safe < 70%`, `Semi-Critical 70–90%`, `Critical 90–100%`, `Over-Exploited >= 100%`) with depth proxy fallback.
  - Includes `data/raw/cgwb/stage_of_development.json` containing CGWB 2023 Annexure-III block benchmarks for Nagpur (`Nagpur`, `Hingna`, `Kamptee`, `Saoner`, `Kalmeshwar`, `Umred`), Mehsana, and Jaipur.
  - `trend.py` computes date-span-aware confidence (`span_months >= 12` & `R^2 > 0.7`) rather than naive row count.
- **Defects & Limitations for SDG-04:**
  - Forecasting is strictly global OLS linear regression (`np.polyfit(x, y, 1)`) over all valid readings, ignoring seasonality, rainfall, temperature, ET, and multi-horizon non-linearities.
  - Advisory engine calls Gemini directly on station summary stats with no document RAG or policy chunk citations.

### 2.3 `kit25csbskavinsathyas-bit/smart-groundwater-dss`
- **Inspected files:** `README.md`, `backend/requirements.txt`, `backend/ml/anomaly_detection.py`, `backend/ml/feature_engineering.py`, `backend/ml/train_model.py`, `backend/ml/predict.py`, `backend/ml/risk_assessment.py`, `backend/ml/priority_engine.py`, `backend/ml/recommendation_engine.py`, `backend/ml/policy_simulation_engine.py`, `backend/services/data_processor.py`.
- **Implemented vs Planned:** Complete 12-phase prototype backed by MySQL and a 3,635-row synthetic Tamil Nadu dataset (`seed=42`). Pytest collection failed in our environment because `mysql.connector` is not installed (`connection.py` imports it at module import time).
- **Technical Strengths:**
  - Station-isolated lag and rolling-mean engineering (`groupby("station_id").shift(...)`) and recursive 7-day prediction loop.
  - Clean, bounded parameter validation and diminishing-returns math (`math.sqrt(duration_factor)`) in `policy_simulation_engine.py`.
- **Critical Scientific Bugs Found (Do NOT Copy Verbatim):**
  - **Future leakage in `anomaly_detection.py` (lines 53–54):** Computes `q1 = gw.quantile(0.25)` and `q3 = gw.quantile(0.75)` across the entire station series before looping through timestamps `i = 0..N-1`.
  - **Future leakage in `data_processor.py` (lines 127–129):** Repairs NaNs using two-sided linear `interpolate()` + `.bfill()`, leaking future water levels backwards.
  - **Hardcoded regional assumptions:** `LAT_BOUNDS = (8.0, 14.0)`, `LON_BOUNDS = (76.0, 81.0)`, `expected_daily_rain = 3.5` (Tamil Nadu specific) and single universal `30.0 mbgl` depth scale in `risk_assessment.py`.

### 2.4 `mehak2006/JalStar`
- **Inspected files:** `README.md`, `backend/requirements.txt`, `backend/app.py`, `backend/models/train.py`, `backend/services/clean.py`, `backend/services/preprocess.py`, `backend/services/forecast.py`, `backend/services/classify.py`.
- **Implemented vs Planned:** Hackathon prototype with Node/MongoDB ingestion, FastAPI + Keras LSTM, and React UI. Contains large committed US/India Census shapefiles (`~37 MB` in `frontend/Districts/` and `frontend/states/`), `mydb.sqlite3` (0 bytes), and hardcoded `DEV_TRIGGER_TOKEN = "dev-secret"`.
- **Critical Scientific & Engineering Bugs Found:**
  - **Centered window leakage (`preprocess.py` line 27):** `rolling(window=7, center=True)` peaks into future readings `t+1..t+3`.
  - **Global MAD & Scaler leakage (`preprocess.py` lines 29–35):** Fits global `mad` and `MinMaxScaler` on the full time series before the 80/20 split in `train.py`.
  - **Train/Inference Scaler Mismatch (`forecast.py` lines 31, 44):** Re-fits a brand new `MinMaxScaler` on the latest 500-row slice inside `load_and_prepare`, feeds those scaled values into the model, then calls `inverse_transform` using the stale global `scaler.gz` fitted on `DWLR_01`.
  - **Hardcoded single station:** `train.py` trains only on `DWLR_01` with univariate depth and wrong sign convention (`wl >= -10` negative depth convention in `classify.py`).
  - **Dependency incompatibility:** `tensorflow>=2.10` is unavailable/problematic on Python 3.14; PyTorch (`torch 2.11.0+cpu` installed locally) is used in AquaSentinel instead.

### 2.5 `abhishekredstar/aquaindex-dwlr-groundwater`
- **Inspected files:** `README.md`, `package.json`, `src/data/stations.js`, `src/lib/hydrology.js`.
- **Implemented vs Planned:** Pure client-side React 19 SPA; no backend, persistence, or real telemetry pipeline.
- **Technical Strengths:**
  - Clean implementation of the Water-Table Fluctuation (WTF) method: `R = sum(dh * Sy * 1000)` (mm) for positive rises `dh > 0.008 m` (filtering sub-centimetre barometric/sensor noise).
  - Useful hydrogeological specific yield (`Sy`) domain table across Indian lithologies (e.g., Deccan basalt `0.02`, Indo-Gangetic alluvium `0.12–0.16`, hard rock/granite `0.015–0.02`), including `DWLR-MH-002` Nagpur Kamptee (`Basalt`, `Sy=0.02`).
- **Defects & Limitations:** Zero QC, zero backend API, zero ML forecasting, seeded PRNG series (`mulberry32`), and a presentation `"Live tick"` that adds artificial sine jitter to the latest value.

### 2.6 `surajgharde/JalNetra`
- **Inspected files:** `README.md`, `backend/pyproject.toml`, `backend/app/core/auth.py`, `backend/app/services/l07_baseline/robust.py`, `backend/app/services/l08_anomaly/temporal.py`, `backend/app/services/l08_anomaly/multivariate.py`, `backend/app/services/l09_fusion/models.py`, `backend/app/services/l10_explain/explain.py`, `backend/app/services/l12_delivery/brief.py`, `backend/app/services/l13_validation/verdict.py`, `backend/app/services/registry/seed_data/nagpur_water_bodies.geojson`.
- **Implemented vs Planned:** Full modular monolith architecture using FastAPI, SQLAlchemy, Alembic, Celery/Redis, Postgres+PostGIS+TimescaleDB, ReportLab, and React+TS+Leaflet. Collection failed locally because `geoalchemy2`/`geopandas` are absent on Python 3.14 (`requires-python = ">=3.11,<3.13"`).
- **Technical Strengths:**
  - Clean layered architecture (`L1..L13`) with idempotent persistence, constant-time `hmac.compare_digest` auth checks, and strict product boundary assertions.
  - Pure-NumPy circular day-of-year median and scaled MAD (`1.4826 * MAD`) with `sigma_floor` protection (`robust.py`).
  - Causal `IsolationForest` trained strictly on historical scenes (`history` excludes `current`) with explicit tracking of imputed features (`multivariate.py`).
  - Additive score attribution contract (`score = base + sum(contributions)`) and clean one-page ReportLab + Matplotlib PDF brief rendering (`brief.py`).
  - Validated OpenStreetMap GeoJSON for Nagpur district water bodies (`nagpur_water_bodies.geojson`, ODbL © OpenStreetMap contributors).
- **Domain Boundary Rule:** JalNetra's satellite water-quality algorithms (NDTI, NDCI, FAI, sediment proxy) are strictly **excluded** from AquaSentinel's hydrogeology pipeline.

---

## 3. Consolidation & Architecture Decisions for AquaSentinel AI

| Capability | Adopted Design Pattern & Origin | Required Modifications / Rebuild |
|---|---|---|
| **Platform Topology** | Modular Monolith (`JalNetra` / `JalDrishti` FastAPI + Celery + TimescaleDB/PostGIS + React/TS) | Dual-engine DB adapter supporting PostgreSQL/TimescaleDB/PostGIS in Docker/prod **and** SQLite fallback for frictionless local evaluation when Docker daemon is offline; optional Celery with fast socket-probe direct async fallback (`JalDrishti`). |
| **Schema & Ingestion** | `DWLR_SIH_26` payload alias adapter + immutable raw store (`JalNetra` pattern) | Normalize arbitrary CSV/JSON payloads (`m_bgl`, elevation + datum, discharge units, UTC normalization), immutable `raw_readings` table with idempotency hash constraint. |
| **4-Layer Sensor QC** | `DWLR_SIH_26` Layer-1 rules + `JalNetra` causal DOY median/MAD & `IsolationForest` + cross-station peer corroboration | Rebuild completely causal (strictly `t <= eval_time`, zero `.bfill()` or `center=True`), add Hampel filter, Page-Hinkley/CUSUM drift detector, flatline spread detector, and **decoupled** `SensorFaultAssessment` vs `AquiferDepletionAssessment`. |
| **Hydrology & Recharge** | `aquaindex` WTF method (`Sy * dh`) + `JalDrishti` CGWB Stage of Extraction (%) | Explicit unit conversions, clear separation of measured rise vs estimated WTF recharge vs official CGWB assessment (`UNKNOWN`/`ESTIMATED` when missing), Nagpur Deccan basalt/alluvium `Sy` profiles. |
| **Multi-Horizon Forecasting** | `smart-groundwater-dss` station-isolated lags + `JalStar` sequence concept | Rebuild from scratch in **PyTorch** (LSTM/GRU + hybrid) alongside **XGBoost**, **Random Forest**, and 3 baselines across **7d, 1m, 6m** horizons with strict chronological holdouts and train-only fitted scalers. |
| **Policy RAG & Grounding** | New subsystem (ChromaDB + local vector/BM25 hybrid fallback) | Grounded in real CGWB / Atal Bhujal Yojana / Maharashtra GSDA / India-WRIS documents with exact document title, authority, date, page, section, and verbatim excerpt; deterministic rule fallback if vector index offline. |
| **Multilingual & Governance** | `DWLR_SIH_26` 7-state lifecycle + `JalDrishti` role concepts + `JalNetra` PDF briefs | 4 strict server-side RBAC roles (`Policymaker`, `Researcher`, `Water Manager`, `Field Officer`) with JWT + bcrypt, geo-tagged officer reports, Bhashini translation adapter with 20+ language metadata and deterministic EN/MR/HI offline templates preserving numbers/units/citations. |
| **Nagpur GIS & UX** | `JalNetra` Nagpur GeoJSON + `JalDrishti`/`aquaindex` Leaflet GIS + `DWLR_SIH_26` demo replay | Government-grade pure-white + deep-navy analytical UI (16 modules), historical time slider digital twin, Crisis Replay Studio with decoupled fault injector, and sub-60s one-command CLI evaluator. |

---

## 4. Dependency Compatibility Notes (Local Python 3.14 Environment)
- Verified locally installed and operational: `fastapi 0.115.0`, `pydantic 2.13.4`, `sqlalchemy 2.0.35`, `alembic 1.18.4`, `pandas 3.0.2`, `numpy 2.4.4`, `scipy 1.17.1`, `scikit-learn 1.8.0`, `xgboost 3.2.0`, `torch 2.11.0+cpu`, `chromadb 1.5.5`, `celery 5.6.3`, `redis 7.4.0`, `psycopg2 2.9.11`, `asyncpg 0.31.0`, `reportlab 4.4.10`, `pypdf 6.9.2`, `pdfplumber 0.11.9`, `pytest 9.1.1`.
- Not installed locally (Python 3.14 constraints): `tensorflow` (replaced with PyTorch `torch`), `mysql-connector-python` (replaced with PostgreSQL/TimescaleDB + SQLite), `geopandas`/`rasterio` (not needed; lightweight GeoJSON + Haversine + PostGIS handles all vector GIS cleanly), `shap` (TreeSHAP / exact leaf-path & permutation feature contributions computed natively via XGBoost `pred_contribs=True` which implements exact TreeSHAP directly in C++ inside `xgboost`!).
