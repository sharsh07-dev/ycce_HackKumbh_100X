# AquaSentinel AI — Data Dictionary & Schema Reference

## 1. Standardized DWLR Schema & Unit/Datum Rules
| Field | Canonical Unit | Notes |
|---|---|---|
| `station_code` / `station_id` | String (<=64) | Supports `station_id`, `dwlr_id`, `station_code`, `deviceId`. Unseen stations auto-register dynamically. |
| `timestamp` | UTC ISO 8601 | Normalized from IST (`+05:30`), ISO strings, or `DD-MM-YYYY HH:MM` via `parse_timestamp_utc`. |
| `water_level_depth_m` | `m_bgl` (meters below ground level) | Higher value = deeper/more stressed water table. Converts `cm_bgl` (`/100`), `ft_bgl` (`*0.3048`), and `m_asl` (`datum_m - elevation_m`). |
| `water_level_asl_m` | `m_asl` | Stored separately; never confused with depth below ground level. |
| `discharge_lps` | Liters/sec (`lps`) | Converts `m3/hr`, `m3/day`, `cumec` into `lps`. |

## 2. Database Tables (28 Core Entities)
- **RBAC & Audit:** `roles`, `users`, `audit_logs`
- **Spatial & Hydrogeology:** `aquifers` (Deccan Basalt `Sy=0.02`, Kanhan Alluvium `Sy=0.095`, Gondwana Fringe `Sy=0.045`), `assessment_units` (CGWB 2023 Nagpur talukas), `stations`
- **Telemetry & QC (TimescaleDB Hypertables on `timestamp`):** `raw_readings` (immutable, unique `(station_id, timestamp, payload_hash)`), `validated_readings` (retains `raw_value_m_bgl`, `validated_value_m_bgl`, `qc_status`, `fault_type`, `sensor_fault_score`, `depletion_score`, `forecast_eligible`, `rule_version`), `qc_events`, `sensor_health`, `hydromet_observations`
- **Hydrology:** `recharge_assessments` (WTF rise vs modelled vs official MCM), `extraction_assessments` (Stage % marked `OFFICIAL`, `ESTIMATED`, or `UNKNOWN`)
- **Forecasting:** `model_registry`, `forecast_runs`, `forecast_points`
- **Policy & Crisis:** `policy_documents`, `policy_chunks`, `alerts`, `alert_evidence`, `interventions`, `intervention_scenarios`
- **Field Governance & Evaluation:** `officer_tickets`, `field_reports` (GPS lat/lon/accuracy, photos, offline draft flag, supervisor status), `outcomes`, `notifications`, `evaluation_runs`
