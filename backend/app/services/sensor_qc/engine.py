"""4-Layer Causal DWLR Sensor Quality Control & Fault-vs-Depletion Discrimination Engine.

Design invariants:
1. STRICT CAUSALITY: All rolling baselines, Hampel MAD, IQR, IsolationForest, and drift statistics
   at timestamp t_i use ONLY observations strictly prior to or at t_i (never future observations!).
2. DECOUPLED ASSESSMENTS: Produces independent `SensorFaultAssessment` and `AquiferDepletionAssessment`.
3. NO SILENT DROPS / NO OVER-SMOOTHING: Preserves raw measurements, marks status explicitly
   (VALID/SUSPECT/INVALID/MISSING/IMPUTED/DELAYED), and never suppresses genuine sustained depletion.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.ensemble import IsolationForest

from app.schemas.telemetry import (
    AquiferDepletionAssessment,
    NormalizedReading,
    ReadingQCResult,
    SensorFaultAssessment,
    StationFivePointAssessment,
)

RULE_VERSION = "qc-v1.0.0"
SENTINEL_VALUES = {-999.0, -9999.0, 999.0, 9999.0, -99.9, 99999.0, -99999.0}
MAD_SCALE = 1.4826


@dataclass
class PeerDeltaContext:
    peer_count: int
    comparable_peer_count: int
    median_delta_24h_m: Optional[float]
    median_delta_72h_m: Optional[float]
    peers_declining_count: int
    peer_details: List[Dict[str, Any]]


@dataclass
class StationContext:
    station_code: str
    well_depth_m: float = 80.0
    aquifer_type: str = "Deccan Basalt"
    specific_yield: float = 0.02
    watch_threshold_m: float = 12.0
    warning_threshold_m: float = 15.0
    critical_threshold_m: float = 18.0
    emergency_threshold_m: float = 22.0
    expected_cadence_hours: float = 6.0
    datum_m: Optional[float] = None
    allow_artesian: bool = False


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _robust_median_mad(values: np.ndarray, sigma_floor: float = 0.08) -> Tuple[float, float]:
    med = float(np.median(values))
    mad = float(np.median(np.abs(values - med)))
    sigma = max(MAD_SCALE * mad, sigma_floor)
    return med, sigma


class MultiLayerSensorQCEngine:
    """Causal multi-layer DWLR QC and fault-vs-depletion discriminator."""

    def __init__(
        self,
        *,
        hampel_z_threshold: float = 4.5,
        sudden_jump_m_per_6h: float = 2.0,
        flatline_min_points: int = 5,
        flatline_max_spread_m: float = 0.002,
        drift_cusum_threshold: float = 0.42,
        min_ml_history: int = 24,
    ) -> None:
        self.hampel_z_threshold = hampel_z_threshold
        self.sudden_jump_m_per_6h = sudden_jump_m_per_6h
        self.flatline_min_points = flatline_min_points
        self.flatline_max_spread_m = flatline_max_spread_m
        self.drift_cusum_threshold = drift_cusum_threshold
        self.min_ml_history = min_ml_history

    def evaluate_stream(
        self,
        station_ctx: StationContext,
        readings: List[NormalizedReading],
        *,
        prior_valid_history: Optional[List[Dict[str, Any]]] = None,
        peer_context: Optional[PeerDeltaContext] = None,
        eval_now: Optional[datetime] = None,
    ) -> Tuple[List[ReadingQCResult], List[Dict[str, Any]], StationFivePointAssessment]:
        """Evaluate an ordered or unordered batch of readings strictly causally.

        Returns:
          - per-reading `ReadingQCResult` list (in chronological order)
          - detected missing gap records (explicit MISSING slots, never silently ignored)
          - overall `StationFivePointAssessment`
        """
        now_utc = eval_now or datetime.now(timezone.utc)
        sorted_readings = sorted(readings, key=lambda r: r.timestamp_utc)

        # Build causal valid history buffer from pre-existing DB readings strictly before batch start
        valid_hist: List[Dict[str, Any]] = []
        seen_timestamps: set[datetime] = set()
        if prior_valid_history:
            first_batch_ts = sorted_readings[0].timestamp_utc if sorted_readings else now_utc
            for h in sorted(prior_valid_history, key=lambda x: x["timestamp"]):
                hts = h["timestamp"]
                if hts.tzinfo is None:
                    hts = hts.replace(tzinfo=timezone.utc)
                if hts < first_batch_ts and h.get("qc_status") == "VALID" and h.get("value") is not None:
                    valid_hist.append({"timestamp": hts, "value": float(h["value"]), "rain": float(h.get("rain") or 0.0)})
                    seen_timestamps.add(hts)

        results: List[ReadingQCResult] = []
        missing_gaps: List[Dict[str, Any]] = []

        # Maintain rolling causal drift state (Page-Hinkley positive/negative residual accumulator vs peers/baseline)
        cusum_pos = 0.0
        cusum_neg = 0.0
        recent_raw_values: List[float] = [h["value"] for h in valid_hist[-12:]]
        recent_diffs: List[float] = []
        depletion_streak = 0
        streak_start_val: Optional[float] = valid_hist[-1]["value"] if valid_hist else None

        # Fit causal IsolationForest once on prior valid history (re-fitted periodically in long batches)
        iforest_model: Optional[IsolationForest] = None
        iforest_last_fit_len = 0

        last_received_ts: Optional[datetime] = valid_hist[-1]["timestamp"] if valid_hist else None

        for idx, rec in enumerate(sorted_readings):
            ts = rec.timestamp_utc
            val = rec.depth_m_bgl
            prev_ts = last_received_ts

            # Check missing timestamp gaps (> 1.5x expected 6h cadence = > 9h) against last received reading
            if prev_ts is not None and ts > prev_ts:
                gap_h = (ts - prev_ts).total_seconds() / 3600.0
                if gap_h > station_ctx.expected_cadence_hours * 1.5:
                    missed_slots = max(1, int(round(gap_h / station_ctx.expected_cadence_hours)) - 1)
                    gap_ts = prev_ts + timedelta(hours=station_ctx.expected_cadence_hours)
                    missing_gaps.append({
                        "station_code": station_ctx.station_code,
                        "gap_start_utc": prev_ts.isoformat(),
                        "gap_end_utc": ts.isoformat(),
                        "expected_timestamp_utc": gap_ts.isoformat(),
                        "gap_hours": round(gap_h, 2),
                        "missed_slots": missed_slots,
                        "qc_status": "MISSING",
                        "fault_type": "missing_timestamps",
                    })
            if last_received_ts is None or ts > last_received_ts:
                last_received_ts = ts

            # --- LAYER 1: Deterministic Validation ---
            l1_fault = self._check_layer1(station_ctx, rec, val, ts, seen_timestamps, now_utc)
            if l1_fault is not None:
                seen_timestamps.add(ts)
                # Duplicate or delayed valid reading handling
                if l1_fault.reading_status == "DELAYED" and val is not None:
                    # Keep delayed value for audit; evaluate whether it continues trend
                    pass
                results.append(
                    ReadingQCResult(
                        station_code=station_ctx.station_code,
                        timestamp_utc=ts,
                        raw_value_m_bgl=rec.raw_value,
                        validated_value_m_bgl=val if l1_fault.reading_status == "DELAYED" else None,
                        sensor_fault=l1_fault,
                        aquifer_depletion=AquiferDepletionAssessment(
                            depletion_score=0.0,
                            is_genuine_depletion=False,
                            persistence_steps=depletion_streak,
                            outcome_classification="Possible sensor fault" if l1_fault.reading_status == "SUSPECT" else "Confirmed data-quality failure",
                            explanation=f"Aquifer depletion assessment suppressed for this reading: {l1_fault.explanation}",
                        ),
                    )
                )
                continue

            assert val is not None
            seen_timestamps.add(ts)
            prev_raw_val = recent_raw_values[-1] if recent_raw_values else None
            raw_step = (val - prev_raw_val) if prev_raw_val is not None else 0.0
            recent_raw_values.append(val)

            # --- LAYER 2: Causal Statistical & Signal Anomaly Detection ---
            # 2a. Flatline / stuck sensor check
            flatline_hit = False
            if len(recent_raw_values) >= self.flatline_min_points:
                tail_k = recent_raw_values[-self.flatline_min_points :]
                if max(tail_k) - min(tail_k) <= self.flatline_max_spread_m:
                    flatline_hit = True

            # 2b. Causal rolling median / MAD / Hampel & IQR (using ONLY valid_hist)
            med_hist: Optional[float] = None
            sigma_hist: Optional[float] = None
            z_robust = 0.0
            iqr_outlier = False
            if len(valid_hist) >= 6:
                window_vals = np.array([h["value"] for h in valid_hist[-48:]], dtype=np.float64)
                med_hist, sigma_hist = _robust_median_mad(window_vals, sigma_floor=0.08)
                z_robust = (val - med_hist) / sigma_hist
                q1, q3 = np.percentile(window_vals, [25, 75])
                eff_iqr = max(float(q3 - q1), 0.35)
                if val > q3 + 3.0 * eff_iqr or val < q1 - 3.0 * eff_iqr:
                    iqr_outlier = True

            # 2c. Immediate rate-of-change vs previous valid reading
            delta_prev = 0.0
            dt_hours = station_ctx.expected_cadence_hours
            rate_m_per_hr = 0.0
            if valid_hist:
                prev_val = valid_hist[-1]["value"]
                dt_hours = max(0.5, (ts - valid_hist[-1]["timestamp"]).total_seconds() / 3600.0)
                delta_prev = val - prev_val
                rate_m_per_hr = abs(delta_prev) / dt_hours
                recent_diffs.append(delta_prev)
                recent_diffs = recent_diffs[-8:]

            # 2d. Intermittent sensor instability (rapid oscillating zig-zag jumps)
            instability_hit = False
            if len(recent_diffs) >= 5:
                sign_flips = sum(
                    1 for a, b in zip(recent_diffs[:-1], recent_diffs[1:]) if (a > 0.35 and b < -0.35) or (a < -0.35 and b > 0.35)
                )
                if sign_flips >= 3:
                    instability_hit = True

            # --- LAYER 3: Causal ML IsolationForest ---
            ml_score = 0.0
            ml_flagged = False
            if len(valid_hist) >= self.min_ml_history:
                if iforest_model is None or (len(valid_hist) - iforest_last_fit_len) >= 60:
                    iforest_model = self._fit_causal_iforest(valid_hist[-120:])
                    iforest_last_fit_len = len(valid_hist)
                if iforest_model is not None and (abs(z_robust) >= 1.5 or abs(delta_prev) >= 0.45):
                    feat = self._build_iforest_row(valid_hist, val, rec.rainfall_mm or 0.0, dt_hours)
                    df_val = float(iforest_model.decision_function(feat.reshape(1, -1))[0])
                    ml_flagged = df_val < 0.0
                    ml_score = float(min(1.0, max(0.0, 0.5 - df_val * 2.5)))

            # --- LAYER 4: Cross-Station Corroboration & Persistence Lookahead-Free Discrimination ---
            # Check local causal persistence: is the reading part of a sustained multi-step trajectory?
            # Note: strictly causal! Only uses current + prior steps in the stream (or confirmed previous steps).
            # Update Page-Hinkley / CUSUM residual against peer or seasonal expectation
            if med_hist is not None:
                step_resid = val - med_hist
                # Drift indicator: smooth sustained offset without peer corroboration or step-wise sensor creep
                peer_delta_24h = peer_context.median_delta_24h_m if peer_context else None
                peer_agrees = (
                    peer_context is not None
                    and peer_context.comparable_peer_count > 0
                    and peer_delta_24h is not None
                    and (step_resid * peer_delta_24h > 0)
                    and abs(peer_delta_24h) >= 0.20
                )
                if not peer_agrees and abs(raw_step) < 0.65:
                    # Smooth monotonic creep when peers are flat (track step-to-step & residual shift)
                    inc = step_resid if abs(delta_prev) > 0.6 else delta_prev
                    cusum_pos = max(0.0, cusum_pos + (raw_step if abs(cusum_pos) >= 0.4 else inc) - 0.02)
                    cusum_neg = min(0.0, cusum_neg + (raw_step if abs(cusum_neg) >= 0.4 else inc) + 0.02)
                else:
                    cusum_pos *= 0.5
                    cusum_neg *= 0.5

            # Check genuine depletion evidence (persisting deepening, threshold proximity, peer/rain/discharge)
            if delta_prev > 0.05:
                if depletion_streak == 0:
                    streak_start_val = valid_hist[-1]["value"] if valid_hist else val
                depletion_streak += 1
            elif delta_prev < -0.15:
                depletion_streak = 0
                streak_start_val = val

            cumulative_drop = round(val - (streak_start_val if streak_start_val is not None else val), 3)
            # Also track 7-day net decline from trailing valid median
            net_decline_7d = round(val - med_hist, 3) if med_hist is not None else 0.0

            # Key Spike vs Genuine Depletion Gate:
            # An isolated spike/drop jumps sharply in one step (|delta_prev| >= sudden_jump_m_per_6h AND |z_robust| >= hampel_z_threshold)
            # AND is NOT preceded by monotonic progressive depletion OR has implausible 6h velocity (> 0.35 m/h) without extreme rain/discharge
            is_abrupt_jump = abs(delta_prev) >= self.sudden_jump_m_per_6h and rate_m_per_hr >= 0.32
            is_extreme_hampel = abs(z_robust) >= self.hampel_z_threshold and (len(valid_hist) >= 8)

            # Check if previous step was ALSO anomalous and snapped back, OR if current step is a wild 1-step jump
            # Note: If a genuine rapid depletion has already built up gradually across >= 3 consecutive declining steps
            # (e.g., +0.4m, +0.45m, +0.5m) OR matches peer drawdown, do NOT discard it as a spike!
            has_gradual_buildup = depletion_streak >= 3 and not is_abrupt_jump
            peer_corroborated = bool(
                peer_context
                and peer_context.comparable_peer_count >= 1
                and peer_context.peers_declining_count >= 1
                and (peer_context.median_delta_24h_m or 0.0) >= 0.20
            )
            rain_deficit = (rec.rainfall_mm or 0.0) < 2.0
            high_extraction = (rec.discharge_lps or 0.0) >= 4.0

            # --- Fault Classification Decision ---
            fault_type = "none"
            qc_status = "VALID"
            fault_score = 0.0
            methods: List[str] = ["L1_deterministic"]
            forecast_eligible = True
            fault_reason = "Passed all causal validation, statistical, ML, and peer checks."

            if flatline_hit:
                qc_status = "SUSPECT"
                fault_type = "flatline_stuck_sensor"
                fault_score = 0.94
                forecast_eligible = False
                methods.append("L2_flatline_spread")
                fault_reason = (
                    f"Flatline/stuck transducer suspected: last {self.flatline_min_points} readings vary by "
                    f"<= {self.flatline_max_spread_m}m."
                )
            elif instability_hit:
                qc_status = "SUSPECT"
                fault_type = "intermittent_instability"
                fault_score = 0.86
                forecast_eligible = False
                methods.append("L2_oscillation_flip")
                fault_reason = "Intermittent sensor instability: rapid alternating positive/negative jumps (>0.35m) across consecutive 6h slots."
            elif (
                (cusum_pos >= self.drift_cusum_threshold or abs(cusum_neg) >= self.drift_cusum_threshold)
                and not peer_corroborated
                and not high_extraction
                and abs(raw_step) < 0.65
                and peer_context is not None
                and peer_context.comparable_peer_count >= 1
                and abs(peer_context.median_delta_72h_m or 0.0) < 0.15
            ):
                qc_status = "SUSPECT"
                fault_type = "sensor_drift"
                fault_score = round(min(0.92, 0.65 + 0.1 * max(cusum_pos, abs(cusum_neg))), 3)
                forecast_eligible = False
                methods.extend(["L2_cusum_drift", "L4_cross_station"])
                fault_reason = (
                    f"Suspected transducer calibration drift: steady uncorroborated baseline shift "
                    f"(CUSUM={max(cusum_pos, abs(cusum_neg)):.2f}m, raw_step={raw_step:+.2f}m) while {peer_context.comparable_peer_count} comparable "
                    f"aquifer peers moved median {peer_context.median_delta_72h_m or 0.0:+.2f}m over 72h."
                )
            elif is_abrupt_jump and (is_extreme_hampel or abs(delta_prev) >= 3.5) and not has_gradual_buildup:
                # Distinguish spike (depth jumped down/higher m_bgl) vs drop (depth jumped up/lower m_bgl)
                qc_status = "INVALID" if abs(delta_prev) >= 4.0 else "SUSPECT"
                fault_type = "isolated_spike" if delta_prev > 0 else "isolated_drop"
                fault_score = round(min(0.99, 0.72 + 0.05 * min(5.0, abs(z_robust)) + 0.1 * ml_score), 3)
                forecast_eligible = False
                methods.extend(["L2_hampel_mad", "L2_rate_of_change"])
                if ml_flagged:
                    methods.append("L3_isolation_forest")
                if peer_context and peer_context.comparable_peer_count > 0:
                    methods.append("L4_cross_station")
                fault_reason = (
                    f"Abrupt single-interval {'spike' if delta_prev > 0 else 'drop'} of {delta_prev:+.2f}m in {dt_hours:.1f}h "
                    f"(robust z={z_robust:+.2f}, causal median={med_hist:.2f}m bgl) without multi-step buildup or peer corroboration."
                )
            else:
                # Check minor ML flag without rejecting genuine trend
                if ml_flagged:
                    methods.append("L3_isolation_forest_watched")
                    fault_score = round(min(0.38, ml_score * 0.45), 3)
                else:
                    fault_score = round(min(0.15, ml_score * 0.2), 3)

            # --- Genuine Depletion Assessment (Independent!) ---
            # Uncorroborated smooth creep when comparable aquifer peers are flat (<0.10m) and discharge is low (<2.0 lps)
            uncorroborated_flat_peers = bool(
                peer_context is not None
                and peer_context.comparable_peer_count >= 1
                and abs(peer_context.median_delta_72h_m or 0.0) < 0.10
                and not high_extraction
                and (cusum_pos >= 0.35 or abs(cusum_neg) >= 0.35)
                and not is_abrupt_jump
            )
            depletion_score = 0.0
            is_genuine_depletion = False
            rate_m_per_day = 0.0
            if qc_status == "VALID":
                # Only update causal valid history with VALID points! (Prevents spike contamination!)
                valid_hist.append({"timestamp": ts, "value": val, "rain": float(rec.rainfall_mm or 0.0)})
                if len(valid_hist) >= 4:
                    span_days = max(0.25, (ts - valid_hist[max(0, len(valid_hist) - 9)]["timestamp"]).total_seconds() / 86400.0)
                    ref_val = valid_hist[max(0, len(valid_hist) - 9)]["value"]
                    rate_m_per_day = (val - ref_val) / span_days

                # Evidence components for genuine depletion
                s_persist = min(1.0, depletion_streak / 4.0) * 0.30
                s_drop = min(1.0, max(0.0, max(cumulative_drop, net_decline_7d)) / 2.0) * 0.25
                s_thresh = 0.25 if val >= station_ctx.critical_threshold_m else (0.18 if val >= station_ctx.warning_threshold_m else (0.10 if val >= station_ctx.watch_threshold_m else 0.0))
                s_peer = 0.12 if peer_corroborated else 0.0
                s_hydro = (0.04 if rain_deficit else 0.0) + (0.04 if high_extraction else 0.0)
                depletion_score = round(min(1.0, s_persist + s_drop + s_thresh + s_peer + s_hydro), 3)
                is_genuine_depletion = (not uncorroborated_flat_peers) and bool(
                    (depletion_streak >= 3 and cumulative_drop >= 0.45)
                    or (val >= station_ctx.warning_threshold_m and net_decline_7d >= 0.35)
                    or (rate_m_per_day >= 0.25 and depletion_streak >= 2)
                )

            if is_genuine_depletion and val >= station_ctx.warning_threshold_m:
                outcome_cls = "Confirmed threshold breach based on configured policy"
                dep_exp = (
                    f"Confirmed genuine groundwater depletion: depth {val:.2f} m_bgl breached station warning/critical threshold "
                    f"({station_ctx.warning_threshold_m:.1f}/{station_ctx.critical_threshold_m:.1f} m_bgl) across {depletion_streak} persistent steps "
                    f"(cumulative drop {cumulative_drop:+.2f}m, rate {rate_m_per_day:+.2f} m/day)."
                )
            elif is_genuine_depletion:
                outcome_cls = "Probable genuine depletion"
                dep_exp = (
                    f"Probable genuine depletion: sustained decline across {depletion_streak} readings "
                    f"({cumulative_drop:+.2f}m, rate {rate_m_per_day:+.2f} m/day) corroborating real aquifer drawdown."
                )
            elif fault_type != "none":
                outcome_cls = "Possible sensor fault"
                dep_exp = f"Reading quarantined as {fault_type}; isolated from aquifer trend modeling."
            else:
                outcome_cls = "Normal groundwater behaviour"
                dep_exp = f"Water table at {val:.2f} m_bgl within expected seasonal/historical envelope."

            results.append(
                ReadingQCResult(
                    station_code=station_ctx.station_code,
                    timestamp_utc=ts,
                    raw_value_m_bgl=rec.raw_value,
                    validated_value_m_bgl=val if qc_status == "VALID" else None,
                    sensor_fault=SensorFaultAssessment(
                        reading_status=qc_status,
                        fault_type=fault_type,
                        sensor_fault_score=fault_score,
                        forecast_eligible=forecast_eligible,
                        detection_method="+".join(methods),
                        explanation=fault_reason,
                        evidence={
                            "causal_median_m": round(med_hist, 3) if med_hist is not None else None,
                            "causal_sigma_m": round(sigma_hist, 3) if sigma_hist is not None else None,
                            "robust_z": round(z_robust, 2),
                            "delta_prev_m": round(delta_prev, 3),
                            "rate_m_per_hr": round(rate_m_per_hr, 3),
                            "iqr_outlier": iqr_outlier,
                            "ml_iforest_score": round(ml_score, 3),
                            "cusum_pos": round(cusum_pos, 3),
                        },
                    ),
                    aquifer_depletion=AquiferDepletionAssessment(
                        depletion_score=depletion_score,
                        is_genuine_depletion=is_genuine_depletion,
                        persistence_steps=depletion_streak,
                        cumulative_drop_m=cumulative_drop,
                        rate_m_per_day=round(rate_m_per_day, 3),
                        peer_corroboration={
                            "comparable_peers": peer_context.comparable_peer_count if peer_context else 0,
                            "peers_declining": peer_context.peers_declining_count if peer_context else 0,
                            "median_delta_24h_m": peer_context.median_delta_24h_m if peer_context else None,
                        },
                        outcome_classification=outcome_cls,
                        explanation=dep_exp,
                    ),
                )
            )

        summary = self._build_station_five_point(station_ctx, results, missing_gaps, now_utc)
        return results, missing_gaps, summary

    def _check_layer1(
        self,
        station_ctx: StationContext,
        rec: NormalizedReading,
        val: Optional[float],
        ts: datetime,
        seen_timestamps: set[datetime],
        now_utc: datetime,
    ) -> Optional[SensorFaultAssessment]:
        if ts in seen_timestamps:
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="duplicate_record",
                sensor_fault_score=0.95,
                forecast_eligible=False,
                detection_method="L1_timestamp_uniqueness",
                explanation=f"Duplicate timestamp {ts.isoformat()} detected; handled idempotently.",
                evidence={"timestamp": ts.isoformat()},
            )

        if ts > now_utc + timedelta(hours=24):
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="impossible_physical_reading",
                sensor_fault_score=0.98,
                forecast_eligible=False,
                detection_method="L1_future_timestamp",
                explanation=f"Timestamp {ts.isoformat()} is more than 24h in the future relative to evaluation time {now_utc.isoformat()}.",
                evidence={"timestamp": ts.isoformat()},
            )

        if ts.year < 2000:
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="impossible_physical_reading",
                sensor_fault_score=0.96,
                forecast_eligible=False,
                detection_method="L1_epoch_bounds",
                explanation=f"Timestamp {ts.isoformat()} precedes digital DWLR monitoring era (<2000).",
            )

        if val is None or math.isnan(val) or math.isinf(val):
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="missing_timestamps",
                sensor_fault_score=1.0,
                forecast_eligible=False,
                detection_method="L1_null_or_nonfinite",
                explanation="Water level depth measurement is null or non-finite.",
            )

        if val in SENTINEL_VALUES:
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="impossible_physical_reading",
                sensor_fault_score=0.99,
                forecast_eligible=False,
                detection_method="L1_hardware_sentinel",
                explanation=f"Hardware sentinel missing code ({val}) detected; rejected from aquifer series.",
                evidence={"raw_value": val},
            )

        # Unit mismatch check: e.g., cm reported as m (> well_depth * 3) or elevation m_asl reported in m_bgl
        if station_ctx.datum_m and abs(val - station_ctx.datum_m) < 40.0 and val > station_ctx.well_depth_m * 1.5:
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="unit_mismatch",
                sensor_fault_score=0.96,
                forecast_eligible=False,
                detection_method="L1_datum_elevation_confusion",
                explanation=(
                    f"Value {val:.2f} matches station elevation datum (~{station_ctx.datum_m:.1f} m_asl) rather than depth below ground level (well depth {station_ctx.well_depth_m:.1f}m)."
                ),
                evidence={"raw_value": val, "datum_m": station_ctx.datum_m},
            )

        if val > station_ctx.well_depth_m * 3.0 and val <= 20000.0:
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="unit_mismatch",
                sensor_fault_score=0.95,
                forecast_eligible=False,
                detection_method="L1_scale_unit_mismatch",
                explanation=f"Value {val:.2f} exceeds 3x well depth ({station_ctx.well_depth_m:.1f}m), indicating likely cm/mm unit mismatch.",
                evidence={"raw_value": val, "well_depth_m": station_ctx.well_depth_m},
            )

        if (not station_ctx.allow_artesian and val < 0.0) or val > max(station_ctx.well_depth_m * 1.25, 180.0):
            return SensorFaultAssessment(
                reading_status="INVALID",
                fault_type="impossible_physical_reading",
                sensor_fault_score=0.98,
                forecast_eligible=False,
                detection_method="L1_physical_depth_bounds",
                explanation=f"Depth {val:.2f} m_bgl violates physical well bounds (0 to {max(station_ctx.well_depth_m * 1.25, 180.0):.1f}m).",
                evidence={"raw_value": val, "well_depth_m": station_ctx.well_depth_m},
            )

        # Delayed telemetry check (if metadata explicitly stamps received_at > timestamp + 18h)
        recv = rec.metadata.get("received_at")
        if recv:
            try:
                recv_dt = datetime.fromisoformat(str(recv).replace("Z", "+00:00"))
                if (recv_dt - ts).total_seconds() / 3600.0 > 18.0:
                    return SensorFaultAssessment(
                        reading_status="DELAYED",
                        fault_type="delayed_telemetry",
                        sensor_fault_score=0.35,
                        forecast_eligible=True,
                        detection_method="L1_telemetry_latency",
                        explanation="Telemetry packet arrived >18h after measurement timestamp; marked DELAYED.",
                    )
            except Exception:
                pass

        return None

    def _fit_causal_iforest(self, valid_hist: List[Dict[str, Any]]) -> Optional[IsolationForest]:
        rows = []
        for i in range(1, len(valid_hist)):
            dt_h = max(0.5, (valid_hist[i]["timestamp"] - valid_hist[i - 1]["timestamp"]).total_seconds() / 3600.0)
            row = self._build_iforest_row(valid_hist[:i], valid_hist[i]["value"], valid_hist[i]["rain"], dt_h)
            rows.append(row)
        if len(rows) < 16:
            return None
        X = np.vstack(rows)
        return IsolationForest(n_estimators=50, contamination=0.05, random_state=42).fit(X)

    def _build_iforest_row(self, hist: List[Dict[str, Any]], val: float, rain: float, dt_hours: float) -> np.ndarray:
        tail = np.array([h["value"] for h in hist[-12:]], dtype=np.float64)
        med = float(np.median(tail))
        std = float(np.std(tail)) if len(tail) > 1 else 0.05
        prev_val = hist[-1]["value"]
        rate = (val - prev_val) / max(0.5, dt_hours)
        return np.array([val, val - med, rate, std, rain], dtype=np.float64)

    def _build_station_five_point(
        self,
        station_ctx: StationContext,
        results: List[ReadingQCResult],
        missing_gaps: List[Dict[str, Any]],
        now_utc: datetime,
    ) -> StationFivePointAssessment:
        if not results:
            return StationFivePointAssessment(
                station_code=station_ctx.station_code,
                evaluated_at=now_utc,
                sensor_health="OFFLINE",
                groundwater_trend="UNKNOWN",
                depletion_risk="WATCH",
                data_confidence="INSUFFICIENT",
                crisis_status="Insufficient evidence",
                outcome_label="Insufficient evidence",
                latest_valid_depth_m=None,
                sensor_fault_count=0,
                genuine_depletion_flagged=False,
            )

        valid_pts = [r for r in results if r.sensor_fault.reading_status == "VALID" and r.validated_value_m_bgl is not None]
        fault_pts = [r for r in results if r.sensor_fault.fault_type not in ("none", "delayed_telemetry")]
        fault_rate = len(fault_pts) / max(1, len(results))

        if len(valid_pts) == 0:
            sensor_health = "FAULTY"
            data_conf = "INSUFFICIENT"
        elif fault_rate >= 0.30 or len(missing_gaps) >= 3:
            sensor_health = "DEGRADED"
            data_conf = "LOW"
        elif fault_pts or missing_gaps:
            sensor_health = "MINOR_FAULTS_FILTERED"
            data_conf = "MEDIUM"
        else:
            sensor_health = "HEALTHY"
            data_conf = "HIGH"

        latest_valid = valid_pts[-1] if valid_pts else None
        latest_val = latest_valid.validated_value_m_bgl if latest_valid else None
        genuine_any = any(r.aquifer_depletion.is_genuine_depletion for r in valid_pts[-6:])

        # Trend from valid points only
        if len(valid_pts) >= 4:
            first_v = valid_pts[max(0, len(valid_pts) - 12)].validated_value_m_bgl or 0.0
            last_v = latest_val or 0.0
            net = last_v - first_v
            if net >= 0.8:
                gw_trend = "RAPID_DEPLETION"
            elif net >= 0.2:
                gw_trend = "DECLINING"
            elif net <= -0.2:
                gw_trend = "RECOVERING"
            else:
                gw_trend = "STABLE"
        else:
            gw_trend = "INSUFFICIENT_DATA"

        # Risk classification strictly from validated observations + station thresholds
        if latest_val is None:
            dep_risk = "WATCH"
            crisis_status = "Confirmed data-quality failure" if fault_pts else "Insufficient evidence"
        elif latest_val >= station_ctx.emergency_threshold_m and genuine_any:
            dep_risk = "EMERGENCY"
            crisis_status = "Confirmed threshold breach based on configured policy"
        elif latest_val >= station_ctx.critical_threshold_m and (genuine_any or gw_trend in {"DECLINING", "RAPID_DEPLETION"}):
            dep_risk = "CRITICAL"
            crisis_status = "Confirmed threshold breach based on configured policy"
        elif latest_val >= station_ctx.warning_threshold_m or genuine_any:
            dep_risk = "WARNING"
            crisis_status = (
                "Confirmed threshold breach based on configured policy"
                if latest_val >= station_ctx.warning_threshold_m
                else "Probable genuine depletion"
            )
        elif latest_val >= station_ctx.watch_threshold_m:
            dep_risk = "WATCH"
            crisis_status = "Normal groundwater behaviour"
        else:
            dep_risk = "NORMAL"
            crisis_status = "Possible sensor fault" if (fault_pts and not genuine_any) else "Normal groundwater behaviour"

        return StationFivePointAssessment(
            station_code=station_ctx.station_code,
            evaluated_at=now_utc,
            sensor_health=sensor_health,
            groundwater_trend=gw_trend,
            depletion_risk=dep_risk,
            data_confidence=data_conf,
            crisis_status=crisis_status,
            outcome_label=crisis_status,
            latest_valid_depth_m=latest_val,
            sensor_fault_count=len(fault_pts),
            genuine_depletion_flagged=genuine_any,
            evidence={
                "total_readings": len(results),
                "valid_readings": len(valid_pts),
                "filtered_faults": len(fault_pts),
                "missing_gaps": len(missing_gaps),
                "fault_types": sorted({r.sensor_fault.fault_type for r in fault_pts}),
                "thresholds_m": {
                    "watch": station_ctx.watch_threshold_m,
                    "warning": station_ctx.warning_threshold_m,
                    "critical": station_ctx.critical_threshold_m,
                    "emergency": station_ctx.emergency_threshold_m,
                },
            },
        )
