# AquaSentinel AI — Deployment Guide

## Option 1: Docker Compose (PostgreSQL + TimescaleDB + PostGIS + Redis + Celery + FastAPI + React)
```bash
cd aquasentinel-ai
cp .env.example .env
docker compose up -d
docker compose exec backend python /app/scripts/import_data.py
```
- Web UI: `http://localhost:5173`
- API & OpenAPI Docs: `http://localhost:8000/docs`

## Option 2: Local Development (Python 3.11–3.14 + Node 20+)
```bash
cd aquasentinel-ai
pip install -r backend/requirements.txt

# 1. Database Migration & Seed
cd backend
python -m alembic upgrade head
python -m app.db.seed
cd ..

# 2. Generate 10yr Benchmark & Train 7d/1m/6m Models (pre-included in data/ and models/)
python scripts/generate_benchmark_dataset.py
python scripts/train_models.py
python scripts/import_data.py

# 3. Start Backend & Frontend
cd backend && uvicorn app.main:app --host 127.0.0.1 --port 8000
cd frontend && npm install && npm run dev
```

## One-Command 60-Second Live Evaluation
```bash
python scripts/run_live_evaluation.py --input data/evaluation/unseen_dwlr.csv
```
Outputs `docs/EVAL_REPORT.md`, `data/evaluation/evaluation_results.json`, `data/evaluation/qc_ablation_report.csv`, `data/evaluation/forecast_metrics.csv`, and `data/evaluation/latency_report.json`.
