"""End-to-end 60-second live stage & offline resilience verification tests."""

import os
from pathlib import Path


def test_60_second_live_stage_offline_resilient(tmp_path, monkeypatch):
    # Ensure missing external API keys do NOT block live stage
    monkeypatch.setenv("BHASHINI_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    db_file = tmp_path / "live_eval.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    from app.core.config import get_settings
    from app.db.session import reset_engine

    get_settings.cache_clear()
    reset_engine()

    # Import live evaluation runner
    import sys
    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from scripts.inject_faults import create_unseen_stage_dataset
    from scripts.run_live_evaluation import run_live_stage_evaluation

    csv_path = tmp_path / "judge_unseen.csv"
    truth_path = tmp_path / "judge_truth.json"
    create_unseen_stage_dataset(csv_path, truth_path, station_code="JUDGE-UNSEEN-777")

    res = run_live_stage_evaluation(csv_path, truth_path, output_dir=tmp_path, docs_output_dir=tmp_path)

    assert res["latency"]["within_60s_sla"] is True
    assert res["latency"]["total_live_latency_ms"] < 60000.0
    live = res["live_stage"]
    assert live["faults_filtered"] >= 2  # spike + sentinel -999
    assert live["depletion_breaches_detected"] == 1
    assert live["forecasts_refreshed"] == 3  # 7d, 1m, 6m
    assert live["alerts_triggered"] >= 1
    assert live["tickets_created"] >= 1

    st_out = live["stations"][0]
    # Policy recommendations must cite actual retrieved documents
    cits = st_out["crisis"]["policy_citations"]
    assert len(cits) >= 1
    assert any(c["page_number"] >= 1 and len(c["supporting_excerpt"]) > 20 for c in cits)

    # Multilingual alerts must include en, mr, hi with exact station ID preserved
    langs = {m["language_code"]: m for m in st_out["multilingual_alerts"]}
    assert {"en", "mr", "hi"}.issubset(langs.keys())
    assert "JUDGE-UNSEEN-777" in langs["mr"]["message_text"]
    assert "JUDGE-UNSEEN-777" in langs["hi"]["message_text"]
    reset_engine()
