# AquaSentinel AI — REST API Reference

Base URL: `/api/v1` (Interactive OpenAPI docs available at `/docs`)

## System & Auth
- `GET /health` — Backend readiness, database dialect, and preloaded ML bundle status
- `POST /api/v1/auth/login` — Authenticate user (`policymaker`, `researcher`, `manager`, `officer`) -> JWT Bearer token
- `GET /api/v1/auth/me` — Active role & permissions
- `GET /api/v1/auth/audit-logs` — Immutable RBAC audit trail (Policymaker / Water Manager / Researcher)

## Stations, GIS & Digital Twin
- `GET /api/v1/stations` — Filterable DWLR stations (`district`, `taluka`, `risk_level`, `aquifer_type`, `sensor_health`)
- `GET /api/v1/stations/gis/layers` — Stations, Nagpur OSM water bodies GeoJSON, CGWB assessment units, active tickets
- `GET /api/v1/stations/{station_code}/profile` — Full Station Digital Twin (raw vs validated series, QC events, hydrology, 7d/1m/6m forecasts)

## Ingestion & Sensor QC
- `POST /api/v1/telemetry/ingest` — Ingest JSON batch, execute 4-layer causal QC, optionally run downstream pipeline (Water Manager / Researcher / Policymaker)
- `POST /api/v1/telemetry/ingest-csv` — Upload CSV stream for ingestion + evaluation
- `GET /api/v1/telemetry/qc-events` — Filtered QC fault, gap, and genuine depletion events
- `GET /api/v1/telemetry/validated-readings` — Per-reading raw vs validated QC ledger

## Forecasting, Hydrology, Policy RAG & Simulations
- `GET /api/v1/analytics/overview` — Executive network KPIs & recent evaluation SLA runs
- `GET /api/v1/analytics/forecast-metrics` — Chronological holdout comparison across 7 models x 3 horizons
- `POST /api/v1/analytics/forecasts/{station_code}/refresh` — Refresh 7d, 1m, 6m forecasts (`persistence`, `seasonal_mean`, `linear_trend`, `random_forest`, `xgboost`, `lstm`, `hybrid_xgb_lstm`)
- `GET /api/v1/analytics/recharge/{station_code}` — WTF recharge & extraction assessment
- `GET /api/v1/analytics/policy/documents` — Indexed verified policy documents
- `POST /api/v1/analytics/policy/retrieve` — Grounded policy retrieval with exact document, page, section, and excerpt
- `POST /api/v1/analytics/simulate` — Bounded What-If policy simulation
- `GET /api/v1/analytics/replay/scenarios` & `POST /api/v1/analytics/replay/run` — Decoupled Crisis Replay Studio
- `GET /api/v1/analytics/exports/{stations.csv | qc-audit.csv | tickets.csv | district-brief.pdf | station/{code}.pdf}`

## Governance, Multilingual Alerts & Field Reports
- `GET /api/v1/governance/alerts` & `POST /api/v1/governance/alerts/{alert_id}/approve`
- `GET /api/v1/governance/tickets` & `POST /api/v1/governance/tickets/{ticket_id}/assign`
- `POST /api/v1/governance/tickets/{ticket_id}/field-report` — Submit GPS-tagged inspection report (Field Officer / Water Manager)
- `POST /api/v1/governance/field-reports/{report_id}/verify` — Supervisor verification & Outcome closure
- `GET /api/v1/governance/languages`, `GET /api/v1/governance/notifications`, `POST /api/v1/governance/notifications/{id}/acknowledge`
