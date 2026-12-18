# AquaSentinel AI — Scientific Validation & 60-Second Live Evaluation Report

**Evaluation Timestamp:** 2026-12-18T11:42:46.031658+00:00  
**Unseen Input Stream:** `data\evaluation\unseen_dwlr.csv`  
**End-to-End Live Stage Latency:** **2831.35 ms (2.831 s)** — **60-Second SLA Passed: True**

---

## 1. Live 60-Second Stage Outcomes
- **Readings Processed:** 48
- **Sensor Faults Quarantined:** 2
- **Genuine Depletion Breaches Detected:** 1
- **Forecast Horizons Refreshed (7d, 1m, 6m):** 3
- **Grounded Crisis Alerts Triggered:** 1
- **Geo-Tagged Field Officer Tickets Logged:** 1

### Stage Latency Breakdown
| Stage | Duration (ms) |
|---|---|
| `startup_model_preload_ms` | 698.61 |
| `csv_load_ms` | 2.88 |
| `policy_index_ms` | 750.79 |
| `normalize_and_qc_ms` | 423.39 |
| `hydrology_UNSEEN-NGP-STAGE-01_ms` | 17.27 |
| `forecast_7d_1m_6m_UNSEEN-NGP-STAGE-01_ms` | 605.78 |
| `crisis_rag_decision_UNSEEN-NGP-STAGE-01_ms` | 46.1 |
| `ticket_and_multilingual_UNSEEN-NGP-STAGE-01_ms` | 16.84 |

---

## 2. QC Ablation Study: Raw-Uncleaned vs QC-Validated Pipeline
| Scenario | Readings | Raw Uncleaned False Crises | QC Faults Filtered | False Crisis Rate | Fault Precision | Fault Recall | Fault F1 | Depletion Recall | Latency (ms) |
|---|---|---|---|---|---|---|---|---|---|
| `isolated_spike` | 48 | 1 | 2 | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1205.3 |
| `sensor_drift` | 48 | 14 | 24 | 0.0 | 1.0 | 0.923 | 0.96 | 0.0 | 903.84 |
| `flatline` | 48 | 0 | 5 | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1222.82 |
| `missing_timestamp` | 42 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 1243.18 |
| `genuine_rapid_depletion` | 48 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.0 | 1372.0 |
| `combined_fault_and_depletion` | 48 | 2 | 2 | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1344.05 |
| `multi_station_regional_depletion` | 144 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.0 | 3623.83 |

---

## 3. Multi-Horizon Forecasting Chronological Holdout Evaluation (Zero Future Leakage)
| Horizon | Model Family | Champion | MAE (m) | RMSE (m) | R² | PI90 Coverage (%) | Persistence Imp. (%) |
|---|---|---|---|---|---|---|---|
| 7d | `persistence` |  | 0.4112 | 0.815 | 0.5031 | 93.7 | 0.0 |
| 7d | `seasonal_mean` |  | 0.3657 | 0.5714 | 0.7558 | 94.2 | 29.9 |
| 7d | `linear_trend` |  | 0.3121 | 0.5173 | 0.7998 | 91.2 | 36.53 |
| 7d | `random_forest` |  | 0.1819 | 0.4184 | 0.8691 | 94.6 | 48.67 |
| 7d | `xgboost` | YES | 0.1724 | 0.377 | 0.8937 | 96.2 | 53.74 |
| 7d | `lstm` |  | 0.2229 | 0.4703 | 0.8345 | 95.0 | 42.29 |
| 7d | `hybrid_xgb_lstm` |  | 0.1893 | 0.41 | 0.8742 | 95.9 | 49.69 |
| 1m | `persistence` |  | 2.3458 | 3.122 | -0.467 | 59.6 | 0.0 |
| 1m | `seasonal_mean` |  | 1.3028 | 2.395 | 0.1367 | 81.1 | 23.29 |
| 1m | `linear_trend` | YES | 1.3034 | 1.864 | 0.477 | 74.4 | 40.29 |
| 1m | `random_forest` |  | 1.4647 | 2.4511 | 0.0958 | 64.2 | 21.49 |
| 1m | `xgboost` |  | 1.5821 | 2.5609 | 0.0129 | 62.8 | 17.97 |
| 1m | `lstm` |  | 1.3125 | 2.0903 | 0.3424 | 61.6 | 33.04 |
| 1m | `hybrid_xgb_lstm` |  | 1.4307 | 2.3179 | 0.1914 | 63.8 | 25.76 |
| 6m | `persistence` |  | 7.1806 | 8.0652 | -3.0318 | 86.0 | 0.0 |
| 6m | `seasonal_mean` |  | 1.7694 | 2.9263 | 0.4692 | 100.0 | 63.72 |
| 6m | `linear_trend` |  | 2.0295 | 2.9168 | 0.4727 | 70.7 | 63.84 |
| 6m | `random_forest` |  | 1.6872 | 2.9527 | 0.4596 | 73.2 | 63.39 |
| 6m | `xgboost` | YES | 1.669 | 2.8301 | 0.5035 | 74.8 | 64.91 |
| 6m | `lstm` |  | 1.9159 | 3.2374 | 0.3504 | 68.2 | 59.86 |
| 6m | `hybrid_xgb_lstm` |  | 1.747 | 2.9889 | 0.4463 | 71.3 | 62.94 |

---

## 4. Provenance & Methodology Caveats
- Forecast models are trained on the clearly labelled 10-year calibrated Nagpur/Vidarbha benchmark (`data/processed/nagpur_10yr_daily.csv`) with strict chronological target cutoffs and training-only fitted scalers/climatology.
- Policy RAG citations are retrieved from the downloaded 198-page CGWB *Manual on Artificial Recharge of Ground Water* PDF and verified Maharashtra Groundwater Act 2009 / Atal Bhujal Yojana / CGWB 2023 Nagpur block records.
- No external LLM or external Bhashini API call is required on the mandatory 60-second live path.