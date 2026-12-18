"""Critical scientific and unit tests for DWLR normalization, 4-layer QC, and fault vs depletion discrimination."""

from datetime import datetime, timedelta, timezone

from app.schemas.telemetry import NormalizedReading
from app.services.ingestion.pipeline import ingest_and_qc_batch
from app.services.normalization.normalizer import normalize_payload
from app.services.sensor_qc.engine import MultiLayerSensorQCEngine, PeerDeltaContext, StationContext


def _make_series(
    station_code: str,
    start: datetime,
    levels: list[float],
    rain: float = 0.0,
    discharge: float = 0.5,
) -> list[NormalizedReading]:
    out = []
    for i, lvl in enumerate(levels):
        ts = start + timedelta(hours=6 * i)
        out.append(
            normalize_payload(
                {
                    "station_id": station_code,
                    "timestamp": ts.isoformat(),
                    "water_level_depth_m": lvl,
                    "rainfall_mm": rain,
                    "discharge_lps": discharge,
                    "source": "pytest",
                }
            )
        )
    return out


def test_isolated_spike_detected_and_excluded():
    engine = MultiLayerSensorQCEngine()
    ctx = StationContext(station_code="TEST-SPK-01", well_depth_m=70.0)
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    levels = [12.0 + (i % 3) * 0.04 for i in range(16)]
    levels[12] = 24.5  # +12.5m isolated spike
    readings = _make_series("TEST-SPK-01", start, levels)

    results, gaps, summary = engine.evaluate_stream(ctx, readings, eval_now=start + timedelta(days=10))
    spike_res = results[12]
    assert spike_res.sensor_fault.fault_type == "isolated_spike"
    assert spike_res.sensor_fault.forecast_eligible is False
    assert spike_res.validated_value_m_bgl is None
    assert results[13].sensor_fault.reading_status == "VALID"
    assert results[13].sensor_fault.forecast_eligible is True
    assert summary.sensor_fault_count == 1
    assert summary.genuine_depletion_flagged is False


def test_flatline_stuck_sensor_detected():
    engine = MultiLayerSensorQCEngine()
    ctx = StationContext(station_code="TEST-FLT-01")
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    levels = [11.2, 11.25, 11.22, 11.28, 11.30, 11.31, 11.31, 11.31, 11.31, 11.31, 11.31]
    readings = _make_series("TEST-FLT-01", start, levels)
    results, _, _ = engine.evaluate_stream(ctx, readings, eval_now=start + timedelta(days=5))
    flat_flags = [r for r in results if r.sensor_fault.fault_type == "flatline_stuck_sensor"]
    assert len(flat_flags) >= 1
    assert all(not r.sensor_fault.forecast_eligible for r in flat_flags)


def test_sensor_drift_detected_while_peers_flat():
    engine = MultiLayerSensorQCEngine()
    ctx = StationContext(station_code="TEST-DRF-01")
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    # 10 stable baseline + 16 gentle monotonic transducer drift steps without peer movement
    levels = [10.0 + (i % 2) * 0.02 for i in range(10)] + [10.0 + 0.14 * k for k in range(1, 17)]
    readings = _make_series("TEST-DRF-01", start, levels, discharge=0.2)
    flat_peers = PeerDeltaContext(
        peer_count=3,
        comparable_peer_count=3,
        median_delta_24h_m=0.01,
        median_delta_72h_m=0.02,
        peers_declining_count=0,
        peer_details=[],
    )
    results, _, _ = engine.evaluate_stream(ctx, readings, peer_context=flat_peers, eval_now=start + timedelta(days=10))
    drift_hits = [r for r in results if r.sensor_fault.fault_type == "sensor_drift"]
    assert len(drift_hits) >= 1


def test_missing_timestamps_identified_explicitly():
    engine = MultiLayerSensorQCEngine()
    ctx = StationContext(station_code="TEST-GAP-01")
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    raw_indices = [0, 1, 2, 3, 7, 8, 9]  # 18h+ gap (3 missed 6h slots)
    readings = [
        normalize_payload({
            "station_id": "TEST-GAP-01",
            "timestamp": (start + timedelta(hours=6 * i)).isoformat(),
            "water_level_depth_m": 11.5 + 0.04 * (i % 3),
        })
        for i in raw_indices
    ]
    _, gaps, _ = engine.evaluate_stream(ctx, readings, eval_now=start + timedelta(days=5))
    assert len(gaps) == 1
    assert gaps[0]["missed_slots"] == 3
    assert gaps[0]["qc_status"] == "MISSING"


def test_genuine_depletion_not_suppressed_and_combined_with_spike_separated():
    engine = MultiLayerSensorQCEngine()
    ctx = StationContext(
        station_code="UNSEEN-NGP-99",
        well_depth_m=70.0,
        watch_threshold_m=12.0,
        warning_threshold_m=15.0,
        critical_threshold_m=17.5,
        emergency_threshold_m=21.0,
    )
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    # 10 stable baseline around 13.0m, 1 huge spike at index 10 (+12m -> 25.0m),
    # then genuine progressive depletion from 13.1m down to 18.8m across 12 readings!
    levels = [13.0 + (i % 2) * 0.05 for i in range(10)]
    levels.append(25.2)  # injected fault spike
    levels.extend([13.2 + 0.50 * k for k in range(1, 13)])  # genuine sustained rapid depletion crossing 15m and 17.5m

    readings = _make_series("UNSEEN-NGP-99", start, levels, rain=0.0, discharge=6.5)
    peers = PeerDeltaContext(
        peer_count=2,
        comparable_peer_count=2,
        median_delta_24h_m=0.65,
        median_delta_72h_m=1.40,
        peers_declining_count=2,
        peer_details=[],
    )
    results, _, summary = engine.evaluate_stream(ctx, readings, peer_context=peers, eval_now=start + timedelta(days=10))

    # Spike quarantined
    assert results[10].sensor_fault.fault_type == "isolated_spike"
    assert results[10].sensor_fault.forecast_eligible is False

    # Genuine depletion kept valid and confirmed as threshold breach
    tail_valid = results[-1]
    assert tail_valid.sensor_fault.reading_status == "VALID"
    assert tail_valid.sensor_fault.forecast_eligible is True
    assert tail_valid.aquifer_depletion.is_genuine_depletion is True
    assert tail_valid.aquifer_depletion.outcome_classification == "Confirmed threshold breach based on configured policy"
    assert summary.depletion_risk in {"CRITICAL", "EMERGENCY"}
    assert summary.genuine_depletion_flagged is True
    assert summary.sensor_fault_count == 1


def test_idempotent_ingestion_and_unit_conversion(temp_db_session):
    rows = [
        {
            "station_id": "UNSEEN-UNIT-01",
            "timestamp": "2026-12-10T06:00:00+05:30",
            "water_level_depth_m": 1450.0,
            "discharge_m3_hr": 18.0,
            "metadata": {"unit": "cm_bgl", "datum_m": 310.0},
        },
        {
            "station_id": "UNSEEN-UNIT-01",
            "timestamp": "2026-12-10T12:00:00+05:30",
            "water_level_asl_m": 295.2,
            "metadata": {"unit": "m_asl", "datum_m": 310.0},
        },
    ]
    res1 = ingest_and_qc_batch(temp_db_session, rows, source="pytest_unit", eval_now=datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert res1["raw_inserted"] == 2
    assert res1["valid_readings"] == 2
    # Duplicate batch replay must be idempotent
    res2 = ingest_and_qc_batch(temp_db_session, rows, source="pytest_unit", eval_now=datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert res2["raw_inserted"] == 0
    assert res2["duplicates_skipped_idempotently"] == 2
