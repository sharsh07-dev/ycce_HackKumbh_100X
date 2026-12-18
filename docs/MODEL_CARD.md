# AquaSentinel AI — Model Card

## 1. Intended Use & Scope
Multi-horizon groundwater level (m_bgl) forecasting across **7-day (`7d`)**, **1-month (`1m`)**, and **6-month (`6m`)** horizons for Nagpur & Vidarbha DWLR monitoring stations and unseen incoming DWLR telemetry streams.

## 2. Target Formulation & Generalization
Models predict **residual change** `delta_depth = depth(t + H) - depth(t)` using strictly causal features at cutoff `t` and historical monthly climatology fitted only on the training split. Predicting `delta_depth` enables station-independent generalization to unseen wells at arbitrary baseline depths without extrapolating outside training tree ranges.

## 3. Models Compared
- **Baselines:** Persistence (`delta = 0`), Causal Seasonal Mean, Ridge Linear Trend
- **Tabular Tree Ensembles:** Random Forest Regressor, XGBoost Regressor (with native C++ TreeSHAP `pred_contribs=True` explanations)
- **Sequence Deep Learning:** PyTorch 2-layer LSTM + Weather/Static Fusion (`AquiferHybridLSTM`) and Hybrid XGBoost+LSTM blend

## 4. Training Data & Temporal Split Discipline
- **Dataset:** `data/processed/nagpur_10yr_daily.csv` (clearly labelled hydrogeologically calibrated 10-year benchmark across 12 Nagpur/Vidarbha stations, 2016–2026).
- **Zero-Leakage Split:** Separate chronological holdouts per horizon (`7d`: 120d holdout, `1m`: 180d holdout, `6m`: 365d holdout) enforcing `target_date <= split_cutoff` for all training rows and `date > split_cutoff` for all test rows. Scalers and monthly climatologies are fitted exclusively on training rows.

## 5. Known Limitations & Uncertainty
- Training data represents a calibrated hydrogeological benchmark rather than raw live CGWB WIMS observations.
- 90% prediction intervals use training/validation residual spreads (`±1.645 * sigma * sqrt(t/H)`); in-sample tree residuals can underestimate out-of-sample variance compared to Ridge/LSTM unless conformalized on a held-out calibration slice.
- Future rainfall and evapotranspiration at inference use causal historical monthly climatology rather than NWP forecasts and are explicitly labelled as assumptions on every forecast output.
