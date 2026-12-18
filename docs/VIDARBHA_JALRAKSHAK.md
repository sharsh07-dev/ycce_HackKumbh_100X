# VIDARBHA JALRAKSHAK — Architecture, Data Sources, ML Methodology & Coverage Report

## 1. Overview
**VIDARBHA JALRAKSHAK** extends AquaSentinel AI into a multi-source, multi-horizon AI Drought Prediction and Early Warning System covering all **11 districts of Vidarbha, Maharashtra** (Amravati Division: `Amravati`, `Akola`, `Buldhana`, `Washim`, `Yavatmal`; Nagpur Division: `Nagpur`, `Wardha`, `Bhandara`, `Gondia`, `Chandrapur`, `Gadchiroli`).

## 2. Public Data Connectors & Provenance Rules
| Source Key | Provider | Access Mode | Spatial Resolution | Provenance |
|---|---|---|---|---|
| `nasa_power` | NASA POWER Daily API (`power.larc.nasa.gov`) | Open Public API | `0.5° × 0.625°` MERRA-2 Grid | `REANALYSIS` |
| `era5_land_open_meteo` | Copernicus ERA5-Land Archive (`archive-api.open-meteo.com`, `CDS_API_KEY` optional) | Open Public API / CDS Key | `~0.1° (9 km)` Grid | `REANALYSIS` |
| `integrated_chirps_modis_gldas` | CHIRPS + MODIS NDVI/ET + GLDAS Soil Moisture (`data/drought_prediction/Drought_Prediction.csv`) | Local Historical Archive | District-aggregated | `SATELLITE` / `REANALYSIS` |
| `gsda_wris_groundwater` | Maharashtra GSDA / India-WRIS DWLR Telemetry | Verified DB `ValidatedReading` + CSV Upload (`POST /api/v1/data-sources/gsda_wris_groundwater/upload`) | Point Station | `MEASURED` |
| `chirps_v3` / `imd_india` / `modis_mod13q1` | UCSB CHC / IMD Pune / NASA Earthdata | Config Keyed (`CHIRPS_V3_BASE_URL`, `IMD_API_KEY`, `NASA_EARTHDATA_TOKEN`) | `0.05°` / District / `250m` | `AUTH_REQUIRED` until keys set |

**Strict Anti-Fabrication Guarantees**
- Failed or unconfigured connectors explicitly record `FAILED` / `AUTH_REQUIRED` in `jalrakshak_data_sources` & `jalrakshak_ingestion_jobs` and never substitute synthetic numbers.
- Sentinel values (`-999.0`, `-9999.0`, `9999.0`) and out-of-range measurements are flagged (`MISSING_SENTINEL` / `OUT_OF_RANGE`) in `jalrakshak_raw_observations` and kept as `NULL` rather than converted to `0`.

## 3. Feature Engineering & Groundwater Sign Convention
`backend/app/services/jalrakshak/features/feature_builder.py` computes rolling `7/15/30/60/90/120-day` rainfall, calendar-month `SPI-1`, `SPI-3`, `SPI-6`, temperature anomalies, `ET`, `PET`, soil moisture percentiles, `MODIS NDVI` & `VCI%`, agricultural seasons (`Kharif`, `Rabi`, `Zaid`), and groundwater station trends.
- **Groundwater Depth Convention (`m bgl`)**: Larger `m bgl` means a **deeper** water table (higher stress); positive `gwl_trend_*` indicates decline.
- Districts with `0` verified monitoring stations never display interpolated station levels (`station_count == 0` -> `groundwater_risk_prob = None`, composite weights dynamically re-normalized `0.50 Meteorological + 0.50 Agricultural`).

## 4. Multi-Horizon Models & Chronological Backtesting
- Separate champion models (`XGBoost`, `Random Forest`) and baselines (`Climatology`, `Persistence`) are trained independently per horizon (`30`, `60`, `90`, `120`, `180` days) via expanding-window chronological folds (zero future leakage or random shuffling).
- Every prediction attaches 90% conformal uncertainty intervals, native XGBoost **TreeSHAP** (`pred_contribs=True`) top drivers, localized EN/HI/MR narratives, full input cutoff & dataset provenance, and abstains cleanly (`INSUFFICIENT_DATA`) when completeness drops below `40%`.
- Early warnings (`NEW -> ACKNOWLEDGED -> ACTION_IN_PROGRESS -> RESOLVED`) and hydrogeology-suitability-checked interventions require audit-logged field remarks before resolution.

## 5. Known Limitations & Coverage Status
1. Real-time daily station DWLR telemetry is currently seeded for stations inside **Nagpur, Wardha, and Amravati** districts (`station_count > 0`); uploading GSDA/India-WRIS CSV extracts unlocks the remaining 8 Vidarbha districts for groundwater depletion modeling.
2. IMD (`api.imd.gov.in`) and NASA Earthdata (`MOD13Q1`) require agency/Earthdata tokens (`IMD_API_KEY`, `NASA_EARTHDATA_TOKEN` in `.env`) to automate live fetches; without tokens they report `AUTH_REQUIRED` honestly.
3. Horizons >= 90 days (`90d`, `120d`, `180d`) are explicitly flagged as seasonal probabilistic outlooks based on historical climatology & antecedent soil/hydrology states, not deterministic daily weather predictions.
