# AquaSentinel AI — Evaluation Methodology

## 1. Decoupled Injection & Detection Principle
- `app/services/evaluation/replay_engine.py` generates synthetic fault and genuine-depletion streams (`generate_unseen_scenario_payload`) returning `(unlabelled_rows, hidden_ground_truth)`.
- `MultiLayerSensorQCEngine` and `evaluate_crisis_and_generate_alert` inspect **only** `unlabelled_rows` and never access `hidden_ground_truth` or `scenario_id`.

## 2. QC Ablation Protocol
Across 7 standardized scenarios (`isolated_spike`, `sensor_drift`, `flatline`, `missing_timestamp`, `genuine_rapid_depletion`, `combined_fault_and_depletion`, `multi_station_regional_depletion`), we compare:
- **Raw Uncleaned Pipeline:** Direct threshold exceedance check on uncleaned water levels.
- **QC-Validated Pipeline:** 4-layer causal QC isolation followed by genuine depletion detection.
Metrics recorded: `raw_uncleaned_false_crises`, `qc_false_crisis_rate`, `fault_precision`, `fault_recall`, `fault_f1`, `depletion_recall`, `depletion_f1`, `missed_depletion_rate`, and per-stage latency (ms).

## 3. 60-Second Live Stage Verification
Command: `python scripts/run_live_evaluation.py --input data/evaluation/unseen_dwlr.csv`
Validates unseen ingestion, fault quarantine, genuine depletion classification, 7d/1m/6m forecast refresh, policy RAG retrieval, EN/MR/HI alert generation, field ticket creation, DB persistence, and report generation within `< 60,000 ms` with zero external LLM or live API dependencies.
