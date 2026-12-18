"""
Sensor Quality Control & Fault Detection Engine (Phase 2 of PRD & Integration Spec).
Detects spike (Hampel/MAD + step change), stuck sensor, drift (rolling baseline/CUSUM),
excessive noise, range violations, timestamp faults, and missing intervals.
Never overwrites raw_value; stores explainable QCResult records.
"""
from datetime import datetime, timezone
import json
import math
import statistics
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models.groundwater import GroundwaterReading, GWStation, QCResult

QC_VERSION = "qc-v1.0"


class SensorQCEngine:
    def __init__(
        self,
        hampel_window: int = 7,
        hampel_sigma: float = 3.0,
        max_step_m: float = 2.5,
        stuck_min_run: int = 5,
        drift_window: int = 12,
        drift_threshold_m: float = 1.2,
        noise_window: int = 6,
        noise_std_threshold: float = 0.85,
        min_valid_depth: float = 0.0,
        max_valid_depth: float = 250.0,
    ):
        self.hampel_window = hampel_window
        self.hampel_sigma = hampel_sigma
        self.max_step_m = max_step_m
        self.stuck_min_run = stuck_min_run
        self.drift_window = drift_window
        self.drift_threshold_m = drift_threshold_m
        self.noise_window = noise_window
        self.noise_std_threshold = noise_std_threshold
        self.min_valid_depth = min_valid_depth
        self.max_valid_depth = max_valid_depth

    def run_for_station(
        self,
        db: Session,
        station: GWStation,
        include_synthetic: bool = False,
        simulation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        stmt = select(GroundwaterReading).where(GroundwaterReading.station_id == station.id)
        if simulation_id:
            stmt = stmt.where(GroundwaterReading.simulation_id == simulation_id)
        elif not include_synthetic:
            stmt = stmt.where(GroundwaterReading.is_synthetic == False)  # noqa: E712

        readings = list(
            db.execute(stmt.order_by(GroundwaterReading.timestamp.asc())).scalars().all()
        )
        if not readings:
            return {
                "station_id": station.id,
                "station_code": station.station_code,
                "total_evaluated": 0,
                "valid_count": 0,
                "suspect_count": 0,
                "invalid_count": 0,
                "missing_gaps": [],
                "fault_breakdown": {},
            }

        # Clear prior non-overridden QCResult entries for these reading IDs
        reading_ids = [r.id for r in readings]
        db.execute(
            delete(QCResult).where(
                QCResult.reading_id.in_(reading_ids),
                QCResult.overridden_by.is_(None),
            )
        )

        # Preserve any manual analyst overrides
        overridden_ids = set(
            db.execute(
                select(QCResult.reading_id).where(
                    QCResult.reading_id.in_(reading_ids),
                    QCResult.overridden_by.is_not(None),
                )
            ).scalars().all()
        )

        cadence_hours = max(1, int(station.cadence_hours or 6))
        missing_gaps: List[Dict[str, Any]] = []
        seen_timestamps: set[str] = set()
        fault_breakdown: Dict[str, int] = {}

        # Precompute stuck-sensor runs across numeric valid-range readings
        stuck_indices: set[int] = set()
        run_start = 0
        for idx in range(1, len(readings) + 1):
            prev_val = readings[idx - 1].depth_m_bgl
            curr_val = readings[idx].depth_m_bgl if idx < len(readings) else None
            if (
                idx < len(readings)
                and prev_val is not None
                and curr_val is not None
                and abs(curr_val - prev_val) < 1e-6
            ):
                continue
            run_len = idx - run_start
            if prev_val is not None and run_len >= self.stuck_min_run:
                for k in range(run_start, idx):
                    stuck_indices.add(k)
            run_start = idx

        # Precompute valid numeric values for Hampel / CUSUM / Noise
        vals = [r.depth_m_bgl for r in readings]

        valid_count = 0
        suspect_count = 0
        invalid_count = 0
        last_valid_val: Optional[float] = None

        for idx, r in enumerate(readings):
            if r.id in overridden_ids:
                if r.qc_status == "valid":
                    valid_count += 1
                    if r.depth_m_bgl is not None:
                        last_valid_val = float(r.depth_m_bgl)
                elif r.qc_status == "invalid":
                    invalid_count += 1
                else:
                    suspect_count += 1
                continue

            ts_key = r.timestamp.isoformat() if r.timestamp else f"idx-{idx}"
            if idx > 0 and readings[idx - 1].timestamp and r.timestamp:
                gap_hours = (r.timestamp - readings[idx - 1].timestamp).total_seconds() / 3600.0
                if gap_hours > cadence_hours * 1.75:
                    missing_count = max(1, int(round(gap_hours / cadence_hours)) - 1)
                    missing_gaps.append({
                        "from": readings[idx - 1].timestamp.isoformat(),
                        "to": r.timestamp.isoformat(),
                        "gap_hours": round(gap_hours, 1),
                        "expected_missing_intervals": missing_count,
                    })

            qc_status = "valid"
            fault_type: Optional[str] = None
            method = "range_and_consistency"
            confidence = 0.95
            reason = "Passed range, Hampel spike, stuck-sensor, drift, noise, and timestamp checks."
            params: Dict[str, Any] = {"cadence_hours": cadence_hours}

            val = r.depth_m_bgl
            # 1. Missing value / Range violation
            if val is None or (isinstance(val, float) and math.isnan(val)):
                qc_status = "missing"
                fault_type = "missing"
                method = "null_value_check"
                confidence = 0.99
                reason = "Measurement value is missing (null/NaN)."
            elif val < self.min_valid_depth or val > self.max_valid_depth:
                qc_status = "invalid"
                fault_type = "range"
                method = "physical_range_bounds"
                confidence = 0.99
                reason = (
                    f"Depth {val:.2f} m BGL lies outside physically plausible bounds "
                    f"[{self.min_valid_depth}, {self.max_valid_depth}] m BGL."
                )
                params.update({"min_valid": self.min_valid_depth, "max_valid": self.max_valid_depth})
            # 2. Timestamp duplicate check
            elif ts_key in seen_timestamps:
                qc_status = "suspect"
                fault_type = "timestamp"
                method = "timestamp_uniqueness"
                confidence = 0.96
                reason = f"Duplicate timestamp detected at {ts_key}."
            # 3. Stuck sensor check
            elif idx in stuck_indices:
                qc_status = "suspect"
                fault_type = "stuck"
                method = "consecutive_identical_check"
                confidence = 0.92
                reason = (
                    f"Repeated identical depth reading ({val:.2f} m BGL) across >= {self.stuck_min_run} "
                    "consecutive intervals indicates a potentially stuck sensor."
                )
                params.update({"stuck_min_run": self.stuck_min_run})
            else:
                # 4. Hampel rolling-median + MAD spike check (with safe MAD floor for low-variance windows)
                half = self.hampel_window // 2
                w_start = max(0, idx - half)
                w_end = min(len(vals), idx + half + 1)
                neigh = [
                    v
                    for j, v in enumerate(vals[w_start:w_end], start=w_start)
                    if v is not None and j != idx and self.min_valid_depth <= v <= self.max_valid_depth
                ]
                is_spike = False
                if len(neigh) >= 3:
                    med = statistics.median(neigh)
                    abs_devs = [abs(x - med) for x in neigh]
                    mad = max(0.05, statistics.median(abs_devs))
                    scaled_mad = 1.4826 * mad
                    deviation = abs(val - med)
                    if deviation > self.hampel_sigma * scaled_mad and deviation > 0.75:
                        is_spike = True
                        qc_status = "suspect"
                        fault_type = "spike"
                        method = "hampel_filter"
                        confidence = round(min(0.99, 0.75 + deviation / (10.0 * scaled_mad)), 2)
                        reason = (
                            f"Isolated spike: {val:.2f} m BGL deviates by {deviation:.2f} m from "
                            f"rolling median {med:.2f} m via Hampel/MAD (threshold {self.hampel_sigma * scaled_mad:.2f} m)."
                        )
                        params.update({"rolling_median": round(med, 3), "mad": round(mad, 3), "sigma": self.hampel_sigma})

                # 5. Sudden step-change check against last KNOWN VALID reading (never compare against a flagged spike!)
                if not is_spike and last_valid_val is not None:
                    step = abs(val - last_valid_val)
                    # Check if a single point jumped far from prior valid reading even at series edges
                    local_anchor = statistics.median(neigh) if neigh else last_valid_val
                    if step > self.max_step_m and abs(val - local_anchor) > self.max_step_m * 0.8:
                        qc_status = "suspect"
                        fault_type = "spike"
                        method = "hampel_filter" if len(neigh) >= 3 else "step_rate_of_change"
                        confidence = 0.89
                        reason = (
                            f"Abrupt change of {step:.2f} m from prior valid depth ({last_valid_val:.2f} m) "
                            f"exceeds station step threshold ({self.max_step_m:.2f} m)."
                        )
                        params.update({"step_m": round(step, 3), "max_step_m": self.max_step_m, "prior_valid": round(last_valid_val, 3)})

                # 6. Rolling noise check (exclude single-point spikes from distorting std)
                if qc_status == "valid" and idx >= self.noise_window - 1:
                    n_slice = [
                        v
                        for k, v in enumerate(vals[idx - self.noise_window + 1 : idx + 1], start=idx - self.noise_window + 1)
                        if v is not None and (k == idx or readings[k].qc_status == "valid")
                    ]
                    if len(n_slice) >= 4:
                        diffs = [abs(n_slice[k] - n_slice[k - 1]) for k in range(1, len(n_slice))]
                        sign_flips = sum(
                            1
                            for k in range(1, len(n_slice) - 1)
                            if (n_slice[k] - n_slice[k - 1]) * (n_slice[k + 1] - n_slice[k]) < 0
                        )
                        rolling_std = statistics.stdev(n_slice)
                        if rolling_std > self.noise_std_threshold and sign_flips >= 2 and max(diffs) > 0.8:
                            qc_status = "suspect"
                            fault_type = "noise"
                            method = "rolling_oscillation_std"
                            confidence = 0.82
                            reason = (
                                f"Excessive high-frequency oscillation (std={rolling_std:.2f} m, "
                                f"{sign_flips} sign reversals over {len(n_slice)} intervals)."
                            )
                            params.update({"rolling_std": round(rolling_std, 3)})

                # 7. Suspected drift check (rolling baseline shift without monotonic seasonal context)
                if qc_status == "valid" and idx >= self.drift_window * 2:
                    early = [v for v in vals[idx - self.drift_window * 2 : idx - self.drift_window] if v is not None]
                    recent = [v for v in vals[idx - self.drift_window : idx + 1] if v is not None]
                    if len(early) >= 6 and len(recent) >= 6:
                        shift = statistics.mean(recent) - statistics.mean(early)
                        recent_std = statistics.stdev(recent) if len(recent) > 1 else 0.0
                        # Drift flag: large rapid baseline step with unnaturally low variance or sudden offset
                        if abs(shift) > self.drift_threshold_m * 2.2 and recent_std < 0.25:
                            qc_status = "suspect"
                            fault_type = "drift"
                            method = "rolling_baseline_cusum"
                            confidence = 0.74
                            reason = (
                                f"Suspected sensor offset/drift ({shift:+.2f} m baseline shift with low variance); "
                                "requires calibration verification before assuming aquifer change."
                            )
                            params.update({"baseline_shift_m": round(shift, 3)})

            seen_timestamps.add(ts_key)
            r.qc_status = qc_status
            r.fault_type = fault_type
            r.processed_value = val if qc_status == "valid" else None

            if qc_status == "valid":
                valid_count += 1
                if val is not None:
                    last_valid_val = float(val)
            elif qc_status == "invalid":
                invalid_count += 1
            else:
                suspect_count += 1
                if fault_type:
                    fault_breakdown[fault_type] = fault_breakdown.get(fault_type, 0) + 1

            db.add(
                QCResult(
                    reading_id=r.id,
                    station_id=station.id,
                    status=qc_status,
                    fault_type=fault_type,
                    method=method,
                    confidence=confidence,
                    reason=reason,
                    parameters_json=json.dumps(params),
                    model_version=QC_VERSION,
                )
            )

        db.commit()
        return {
            "station_id": station.id,
            "station_code": station.station_code,
            "total_evaluated": len(readings),
            "valid_count": valid_count,
            "suspect_count": suspect_count,
            "invalid_count": invalid_count,
            "missing_gaps": missing_gaps,
            "fault_breakdown": fault_breakdown,
        }
