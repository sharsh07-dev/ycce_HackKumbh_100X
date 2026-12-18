# AquaSentinel AI — Real-Time Groundwater Intelligence & Crisis Decision OS

**Problem Statement:** HackKumbh 2026 · SDG-04 (Nagpur / Vidarbha DWLR Telemetry & Crisis Governance)  
**Scope:** Pure software hydrogeology signal processing, multi-horizon forecasting, policy-grounded RAG, multilingual crisis alerting, and field-officer governance.

## Core Capabilities
1. **4-Layer Causal Sensor QC & Fault-vs-Depletion Discrimination:** Separates isolated spikes, drops, hardware sentinels (`-999`/`9999`), flatlines, uncorroborated calibration drift, unit mismatches, and missing gaps from genuine sustained aquifer depletion using strictly causal windows (`<= t`).
2. **Hydrology & Recharge Analytics:** Water-Table Fluctuation (WTF) recharge (`R = Sy × Δh`), rainfall lag correlation, and CGWB Stage of Groundwater Extraction (%) with explicit `OFFICIAL` vs `ESTIMATED`/`UNKNOWN` provenance.
3. **Multi-Horizon Forecasting (7d, 1m, 6m):** Strict chronological holdout comparison across Persistence, Seasonal Mean, Linear Ridge, Random Forest, XGBoost (with native TreeSHAP attributions), and PyTorch Hybrid LSTM.
4. **Grounded Policy RAG:** ChromaDB + SQL retrieval over the downloaded 198-page official CGWB *Manual on Artificial Recharge of Ground Water* PDF, *Maharashtra Groundwater (Development and Management) Act, 2009*, *Atal Bhujal Yojana*, and CGWB 2023 Nagpur block assessments.
5. **Multilingual Crisis Alerts & Field Governance Loop:** Bhashini adapter + deterministic offline EN/MR/HI templates across 23 supported languages, plus role-based workflows (`Policymaker`, `Researcher`, `Water Manager`, `Field Officer`) from Alert → Approval → Officer Assignment → Geo-Tagged Field Report → Verification → Outcome Closure, with CSV/PDF exports.
6. **Sub-60s Live Stage Evaluation:** Preloaded ML models and local vector index execute the entire unseen-stream evaluation workflow in ~2 seconds with zero mandatory external API calls.

## Seeded Demo Credentials (Password: `AquaSentinel@2026`)
- `policymaker` (District Nodal Policymaker)
- `researcher` (CGWB Hydrogeologist)
- `manager` (Water Resources Manager)
- `officer` (Field Inspection Officer)

## Quick Start & Evaluation
See [DEPLOYMENT.md](docs/DEPLOYMENT.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md), [EVAL_REPORT.md](docs/EVAL_REPORT.md), and [REPOSITORY_REVERSE_ENGINEERING.md](docs/REPOSITORY_REVERSE_ENGINEERING.md).
