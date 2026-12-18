# AquaSentinel AI — System Architecture

## 1. Architecture Overview
AquaSentinel AI is structured as a **modular monolith** with clean domain services, PostgreSQL/TimescaleDB + PostGIS (with SQLite compatibility for frictionless local evaluation), Redis + Celery asynchronous workers (with fast socket-probe in-process fallback), ChromaDB vector indexing for grounded policy RAG, and a pure-white/deep-navy React + TypeScript GIS analytics platform.

```
[DWLR Telemetry Streams / CSV / Judge Payloads]
                  │
                  ▼
      [Normalization & Unit/Datum Adapter]  ──►  [raw_readings (Immutable Hypertable)]
                  │
                  ▼
   [4-Layer Causal Sensor QC Engine]
   ├─ L1: Deterministic (NaN, Sentinels, Datum/Unit Mismatch, Bounds, Duplicates, Delay)
   ├─ L2: Causal Statistical (Trailing Hampel/MAD, IQR, Rate-of-Change, Flatline, CUSUM Drift, Gaps)
   ├─ L3: Causal ML (Trailing IsolationForest fitted strictly on history <= t)
   └─ L4: Cross-Station Peer Validation (Compatible Lithology <= 75 km)
                  │
         ┌────────┴────────┐
         ▼                 ▼
 [SensorFaultAssessment]  [AquiferDepletionAssessment]
 (Quarantines faults)     (Validates genuine depletion)
         │                 │
         └────────┬────────┘
                  ▼
    [Hydrology & WTF Recharge + CGWB Extraction Stage]
                  │
                  ▼
    [Multi-Horizon Forecast Engine: 7d / 1m / 6m]
    (Persistence, Seasonal, Ridge, RF, XGBoost + TreeSHAP, PyTorch Hybrid LSTM)
                  │
                  ▼
    [Crisis Decision Support + Policy RAG (ChromaDB + Verified CGWB PDF)]
                  │
                  ▼
    [Multilingual Alerts (Bhashini + EN/MR/HI Offline)] ──► [Geo-Tagged Officer Tickets & Outcomes]
```

## 2. Scientific Invariants
1. **Strict Temporal Causality:** No QC threshold, rolling median/MAD, scaler, climatology, or forecast feature uses future timestamps (`> t`).
2. **Decoupled Fault vs Depletion:** `SensorFaultAssessment` and `AquiferDepletionAssessment` are independent outputs; a sensor spike is quarantined without triggering a pumping crisis, while sustained genuine depletion is preserved even when spikes coexist in the same stream.
3. **Sub-60s Live Readiness:** All models and ChromaDB policy chunks preload at startup; no external LLM or live Bhashini HTTP request is required on the mandatory 60-second evaluation path.
4. **PostgreSQL Authoritative Truth:** Redis is transient cache/broker only; raw telemetry, QC states, forecasts, alerts, tickets, GPS reports, outcomes, and audit logs persist transactionally in SQL.
