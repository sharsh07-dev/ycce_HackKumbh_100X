"""DWLR ingestion, idempotent raw persistence, peer lookup, and QC orchestration."""

from __future__ import annotations

import csv
import io
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    Aquifer,
    AssessmentUnit,
    HydrometObservation,
    QCEvent,
    RawReading,
    SensorHealth,
    Station,
    ValidatedReading,
)
from app.schemas.telemetry import NormalizedReading, ReadingQCResult, StationFivePointAssessment
from app.services.normalization.normalizer import normalize_payload
from app.services.sensor_qc.engine import (
    MultiLayerSensorQCEngine,
    PeerDeltaContext,
    StationContext,
    haversine_km,
)


def parse_csv_rows(csv_text: str) -> List[Dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(csv_text))
    return [dict(row) for row in reader]


def get_or_register_station(db: Session, norm: NormalizedReading) -> Station:
    """Lookup station by station_code; dynamically register unseen stations without hardcoding."""
    st = db.execute(select(Station).where(Station.station_code == norm.station_code)).scalar_one_or_none()
    if st is not None:
        return st

    meta = norm.metadata or {}
    raw = norm.raw_payload or {}
    lat = float(meta.get("latitude") or raw.get("latitude") or 21.1458)
    lon = float(meta.get("longitude") or raw.get("longitude") or 79.0882)
    district = str(meta.get("district") or raw.get("district") or "Nagpur")
    state = str(meta.get("state") or raw.get("state") or "Maharashtra")
    taluka = str(meta.get("taluka") or raw.get("taluka") or district)
    aq_type = str(meta.get("aquifer_type") or raw.get("aquifer_type") or "Deccan Basalt")
    sy = float(meta.get("specific_yield") or raw.get("specific_yield") or (0.09 if "alluv" in aq_type.lower() else 0.02))
    well_depth = float(meta.get("well_depth_m") or raw.get("well_depth_m") or 75.0)
    datum_m = float(meta["datum_m"]) if meta.get("datum_m") is not None else None

    aq = db.execute(select(Aquifer).where(Aquifer.lithology.ilike(f"%{aq_type.split()[0]}%"))).scalars().first()
    au = db.execute(
        select(AssessmentUnit).where(
            AssessmentUnit.district.ilike(district),
            AssessmentUnit.taluka.ilike(taluka),
        )
    ).scalars().first()
    if au is None:
        au = db.execute(select(AssessmentUnit).where(AssessmentUnit.district.ilike(district))).scalars().first()
    st = Station(
        station_code=norm.station_code,
        name=str(meta.get("station_name") or raw.get("station_name") or f"DWLR Station {norm.station_code}"),
        state=state,
        district=district,
        taluka=taluka,
        latitude=lat,
        longitude=lon,
        elevation_m_asl=datum_m,
        datum_m=datum_m,
        well_depth_m=well_depth,
        aquifer_id=aq.id if aq else None,
        assessment_unit_id=au.id if au else None,
        aquifer_type=aq_type,
        specific_yield=sy,
        watch_threshold_m=float(meta.get("watch_threshold_m") or 12.0),
        warning_threshold_m=float(meta.get("warning_threshold_m") or 15.0),
        critical_threshold_m=float(meta.get("critical_threshold_m") or 18.0),
        emergency_threshold_m=float(meta.get("emergency_threshold_m") or 22.0),
        threshold_source="Auto-registered unseen station defaults (configurable per aquifer)",
        metadata_json={"auto_registered": True, "source": norm.source},
    )
    db.add(st)
    db.flush()
    return st


def compute_peer_context(
    db: Session,
    target_station: Station,
    ref_time: datetime,
    *,
    radius_km: float = 75.0,
) -> PeerDeltaContext:
    """Compare nearby hydrogeologically compatible stations strictly up to ref_time."""
    all_stations = db.execute(select(Station).where(Station.id != target_station.id, Station.is_active.is_(True))).scalars().all()
    nearby_all = []
    comparable = []
    for peer in all_stations:
        dist = haversine_km(target_station.latitude, target_station.longitude, peer.latitude, peer.longitude)
        if dist <= radius_km:
            nearby_all.append((peer, dist))
            same_lith = (
                peer.aquifer_id == target_station.aquifer_id
                or peer.aquifer_type.lower().split()[0] == target_station.aquifer_type.lower().split()[0]
            )
            if same_lith:
                comparable.append((peer, dist))

    deltas_24h: List[float] = []
    deltas_72h: List[float] = []
    declining_count = 0
    details: List[Dict[str, Any]] = []

    t_72h_ago = ref_time - timedelta(hours=72)
    t_24h_ago = ref_time - timedelta(hours=24)

    for peer, dist in comparable:
        rows = db.execute(
            select(ValidatedReading)
            .where(
                ValidatedReading.station_id == peer.id,
                ValidatedReading.qc_status == "VALID",
                ValidatedReading.timestamp <= ref_time,
                ValidatedReading.timestamp >= t_72h_ago - timedelta(hours=12),
            )
            .order_by(ValidatedReading.timestamp.asc())
        ).scalars().all()
        if len(rows) < 2:
            continue
        latest = rows[-1]
        r24 = min(rows, key=lambda r: abs((r.timestamp.replace(tzinfo=timezone.utc) if r.timestamp.tzinfo is None else r.timestamp) - t_24h_ago))
        r72 = rows[0]
        if latest.validated_value_m_bgl is None or r24.validated_value_m_bgl is None:
            continue
        d24 = latest.validated_value_m_bgl - r24.validated_value_m_bgl
        d72 = latest.validated_value_m_bgl - (r72.validated_value_m_bgl or latest.validated_value_m_bgl)
        deltas_24h.append(d24)
        deltas_72h.append(d72)
        if d24 >= 0.20 or d72 >= 0.35:
            declining_count += 1
        details.append({
            "station_code": peer.station_code,
            "distance_km": round(dist, 1),
            "aquifer_type": peer.aquifer_type,
            "delta_24h_m": round(d24, 3),
            "delta_72h_m": round(d72, 3),
        })

    import numpy as np
    return PeerDeltaContext(
        peer_count=len(nearby_all),
        comparable_peer_count=len(details),
        median_delta_24h_m=round(float(np.median(deltas_24h)), 3) if deltas_24h else None,
        median_delta_72h_m=round(float(np.median(deltas_72h)), 3) if deltas_72h else None,
        peers_declining_count=declining_count,
        peer_details=details,
    )


def ingest_and_qc_batch(
    db: Session,
    raw_rows: List[Dict[str, Any]],
    *,
    source: str = "stream_api",
    default_timezone: str = "UTC",
    eval_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Normalize, archive raw telemetry idempotently, execute 4-layer causal QC, and persist outputs."""
    qc_engine = MultiLayerSensorQCEngine()
    grouped: Dict[str, List[NormalizedReading]] = defaultdict(list)
    normalization_errors: List[Dict[str, Any]] = []

    # First pass: group by station_code after looking up datum if available
    station_cache: Dict[str, Station] = {}
    for idx, row in enumerate(raw_rows):
        try:
            # Preliminary normalize to grab station_code
            norm = normalize_payload(row, default_source=source, default_timezone=default_timezone)
            if norm.station_code not in station_cache:
                st = get_or_register_station(db, norm)
                station_cache[norm.station_code] = st
            else:
                st = station_cache[norm.station_code]
            # Re-run unit conversion if station datum was needed for m_asl
            if norm.raw_unit.lower() in {"m_asl", "asl", "rl_m", "elevation_m"} and norm.depth_m_bgl is None and st.datum_m is not None:
                norm = normalize_payload(row, default_source=source, default_timezone=default_timezone, station_datum_m=st.datum_m)
            grouped[norm.station_code].append(norm)
        except Exception as exc:
            normalization_errors.append({"row_index": idx, "error": str(exc)})

    station_summaries: Dict[str, StationFivePointAssessment] = {}
    qc_results_by_station: Dict[str, List[ReadingQCResult]] = {}
    total_raw_inserted = 0
    total_duplicates_skipped = 0
    total_valid = 0
    total_faults = 0
    total_gaps = 0

    for st_code, norm_list in grouped.items():
        st = station_cache[st_code]
        norm_list.sort(key=lambda r: r.timestamp_utc)
        first_ts = norm_list[0].timestamp_utc
        last_ts = norm_list[-1].timestamp_utc

        # 1. Immutable raw archiving with bulk idempotency check (zero N+1 queries)
        existing_raw_rows = db.execute(
            select(RawReading.id, RawReading.timestamp, RawReading.payload_hash).where(
                RawReading.station_id == st.id,
                RawReading.timestamp >= first_ts,
                RawReading.timestamp <= last_ts,
            )
        ).all()
        existing_raw_map = {
            (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc), ph): rid
            for rid, ts, ph in existing_raw_rows
        }
        existing_hm_ts = {
            (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc))
            for (ts,) in db.execute(
                select(HydrometObservation.timestamp).where(
                    HydrometObservation.station_id == st.id,
                    HydrometObservation.timestamp >= first_ts,
                    HydrometObservation.timestamp <= last_ts,
                )
            ).all()
        }

        raw_id_map: Dict[tuple[datetime, str], str] = {}
        deduped_norms: List[NormalizedReading] = []
        seen_in_batch: set[tuple[datetime, str]] = set()
        raw_to_add: List[RawReading] = []
        hm_to_add: List[HydrometObservation] = []

        for norm in norm_list:
            key = (norm.timestamp_utc, norm.payload_hash)
            if key in existing_raw_map:
                total_duplicates_skipped += 1
                raw_id_map[key] = existing_raw_map[key]
                continue
            rid = str(uuid.uuid4())
            existing_raw_map[key] = rid
            raw_id_map[key] = rid
            raw_to_add.append(
                RawReading(
                    id=rid,
                    station_id=st.id,
                    station_code=st.station_code,
                    timestamp=norm.timestamp_utc,
                    raw_value=norm.raw_value,
                    raw_unit=norm.raw_unit,
                    discharge_lps=norm.discharge_lps,
                    battery_voltage=norm.battery_voltage,
                    signal_csq=norm.signal_csq,
                    temperature_c=norm.temperature_c,
                    source=norm.source,
                    payload_hash=norm.payload_hash,
                    raw_payload=norm.raw_payload,
                )
            )
            total_raw_inserted += 1

            if (norm.rainfall_mm is not None or norm.temperature_c is not None or norm.evapotranspiration_mm is not None) and norm.timestamp_utc not in existing_hm_ts:
                existing_hm_ts.add(norm.timestamp_utc)
                hm_to_add.append(
                    HydrometObservation(
                        station_id=st.id,
                        timestamp=norm.timestamp_utc,
                        rainfall_mm=norm.rainfall_mm or 0.0,
                        temperature_c=norm.temperature_c if norm.temperature_c is not None else 28.0,
                        evapotranspiration_mm=norm.evapotranspiration_mm if norm.evapotranspiration_mm is not None else 4.0,
                        source=norm.source,
                    )
                )

            if key not in seen_in_batch:
                seen_in_batch.add(key)
                deduped_norms.append(norm)

        if raw_to_add:
            db.add_all(raw_to_add)
        if hm_to_add:
            db.add_all(hm_to_add)
        db.flush()

        # If all readings were identical re-transmissions, still evaluate current window if needed
        if not deduped_norms:
            continue

        # 2. Load causal prior valid history (< first_ts)
        prior_rows = db.execute(
            select(ValidatedReading)
            .where(
                ValidatedReading.station_id == st.id,
                ValidatedReading.timestamp < first_ts,
                ValidatedReading.qc_status == "VALID",
            )
            .order_by(ValidatedReading.timestamp.desc())
            .limit(120)
        ).scalars().all()
        prior_hist = [
            {
                "timestamp": r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc),
                "value": r.validated_value_m_bgl,
                "rain": 0.0,
                "qc_status": r.qc_status,
            }
            for r in reversed(prior_rows)
        ]

        peer_ctx = compute_peer_context(db, st, last_ts)
        st_ctx = StationContext(
            station_code=st.station_code,
            well_depth_m=st.well_depth_m,
            aquifer_type=st.aquifer_type,
            specific_yield=st.specific_yield,
            watch_threshold_m=st.watch_threshold_m,
            warning_threshold_m=st.warning_threshold_m,
            critical_threshold_m=st.critical_threshold_m,
            emergency_threshold_m=st.emergency_threshold_m,
            datum_m=st.datum_m,
        )

        qc_results, missing_gaps, five_pt = qc_engine.evaluate_stream(
            st_ctx,
            deduped_norms,
            prior_valid_history=prior_hist,
            peer_context=peer_ctx,
            eval_now=eval_now,
        )
        station_summaries[st_code] = five_pt
        qc_results_by_station[st_code] = qc_results

        # 3. Persist validated readings & QC events in bulk
        norm_lookup = {n.timestamp_utc: n for n in deduped_norms}
        existing_val_ts = {
            (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc))
            for (ts,) in db.execute(
                select(ValidatedReading.timestamp).where(
                    ValidatedReading.station_id == st.id,
                    ValidatedReading.timestamp >= first_ts,
                    ValidatedReading.timestamp <= last_ts,
                )
            ).all()
        }
        val_to_add: List[ValidatedReading] = []
        qc_to_add: List[QCEvent] = []
        for qcr in qc_results:
            n_rec = norm_lookup.get(qcr.timestamp_utc)
            raw_id = raw_id_map.get((qcr.timestamp_utc, n_rec.payload_hash)) if n_rec else None
            if qcr.timestamp_utc not in existing_val_ts:
                existing_val_ts.add(qcr.timestamp_utc)
                val_to_add.append(
                    ValidatedReading(
                        raw_reading_id=raw_id,
                        station_id=st.id,
                        station_code=st.station_code,
                        timestamp=qcr.timestamp_utc,
                        raw_value_m_bgl=qcr.raw_value_m_bgl,
                        validated_value_m_bgl=qcr.validated_value_m_bgl,
                        water_level_asl_m=n_rec.water_level_asl_m if n_rec else None,
                        discharge_lps=n_rec.discharge_lps if n_rec else None,
                        qc_status=qcr.sensor_fault.reading_status,
                        fault_type=qcr.sensor_fault.fault_type,
                        detection_method=qcr.sensor_fault.detection_method,
                        sensor_fault_score=qcr.sensor_fault.sensor_fault_score,
                        depletion_score=qcr.aquifer_depletion.depletion_score,
                        forecast_eligible=qcr.sensor_fault.forecast_eligible,
                        reason=qcr.sensor_fault.explanation,
                        evidence_json={
                            "sensor_fault": qcr.sensor_fault.evidence,
                            "aquifer_depletion": qcr.aquifer_depletion.model_dump(),
                        },
                        rule_version=qcr.sensor_fault.rule_version,
                    )
                )

            if qcr.sensor_fault.reading_status == "VALID":
                total_valid += 1
            if qcr.sensor_fault.fault_type != "none":
                total_faults += 1
                qc_to_add.append(
                    QCEvent(
                        station_id=st.id,
                        timestamp=qcr.timestamp_utc,
                        event_category="COMBINED" if qcr.aquifer_depletion.is_genuine_depletion else "SENSOR_FAULT",
                        fault_type=qcr.sensor_fault.fault_type,
                        qc_status=qcr.sensor_fault.reading_status,
                        sensor_fault_score=qcr.sensor_fault.sensor_fault_score,
                        depletion_score=qcr.aquifer_depletion.depletion_score,
                        corroboration_summary=qcr.aquifer_depletion.peer_corroboration,
                        explanation=qcr.sensor_fault.explanation,
                    )
                )
            elif qcr.aquifer_depletion.is_genuine_depletion:
                qc_to_add.append(
                    QCEvent(
                        station_id=st.id,
                        timestamp=qcr.timestamp_utc,
                        event_category="GENUINE_DEPLETION",
                        fault_type="none",
                        qc_status="VALID",
                        sensor_fault_score=qcr.sensor_fault.sensor_fault_score,
                        depletion_score=qcr.aquifer_depletion.depletion_score,
                        corroboration_summary=qcr.aquifer_depletion.peer_corroboration,
                        explanation=qcr.aquifer_depletion.explanation,
                    )
                )
        if val_to_add:
            db.add_all(val_to_add)
        if qc_to_add:
            db.add_all(qc_to_add)

        # Persist missing gap events explicitly
        for gap in missing_gaps:
            total_gaps += 1
            gap_dt = datetime.fromisoformat(gap["expected_timestamp_utc"])
            db.add(
                QCEvent(
                    station_id=st.id,
                    timestamp=gap_dt,
                    event_category="GAP",
                    fault_type="missing_timestamps",
                    qc_status="MISSING",
                    sensor_fault_score=0.9,
                    depletion_score=0.0,
                    corroboration_summary=gap,
                    explanation=f"Detected {gap['gap_hours']}h telemetry gap ({gap['missed_slots']} missed 6h slots).",
                )
            )

        # Persist SensorHealth summary
        valid_c = sum(1 for q in qc_results if q.sensor_fault.reading_status == "VALID")
        fault_c = sum(1 for q in qc_results if q.sensor_fault.fault_type not in ("none", "delayed_telemetry"))
        completeness = max(0.0, min(100.0, 100.0 * len(deduped_norms) / max(1, len(deduped_norms) + sum(g["missed_slots"] for g in missing_gaps))))
        fault_pct = 100.0 * fault_c / max(1, len(qc_results))
        health_score = round(max(0.0, min(100.0, 0.5 * completeness + 0.5 * (100.0 - fault_pct * 2.0))), 1)
        latest_batt = next((r.battery_voltage for r in reversed(deduped_norms) if r.battery_voltage is not None), None)
        latest_csq = next((r.signal_csq for r in reversed(deduped_norms) if r.signal_csq is not None), None)
        db.add(
            SensorHealth(
                station_id=st.id,
                evaluated_at=last_ts,
                overall_score=health_score,
                sensor_health_status=five_pt.sensor_health,
                data_completeness_pct=round(completeness, 1),
                fault_rate_pct=round(fault_pct, 1),
                battery_voltage=latest_batt,
                signal_csq=latest_csq,
                component_scores={
                    "completeness_pct": round(completeness, 1),
                    "valid_ratio_pct": round(100.0 * valid_c / max(1, len(qc_results)), 1),
                    "fault_rate_pct": round(fault_pct, 1),
                },
                summary=f"{st.station_code}: {five_pt.sensor_health} ({valid_c}/{len(qc_results)} valid, {fault_c} faults filtered, {len(missing_gaps)} gaps).",
            )
        )

    db.flush()
    return {
        "stations_processed": list(station_summaries.keys()),
        "csv_stations": list(grouped.keys()),
        "raw_inserted": total_raw_inserted,
        "duplicates_skipped_idempotently": total_duplicates_skipped,
        "valid_readings": total_valid,
        "faults_filtered": total_faults,
        "missing_gaps_detected": total_gaps,
        "normalization_errors": normalization_errors,
        "station_summaries": {k: v.model_dump() for k, v in station_summaries.items()},
        "qc_results": qc_results_by_station,
    }
