"""
Genuine Groundwater Depletion Detection Engine (Phase 3 of PRD & Integration Spec).
Evaluates ONLY QC-valid observations so isolated sensor spikes never trigger depletion alerts.
Weights (initial prototype configuration):
  - Sustained groundwater depth increase (m BGL): 35%
  - Historical seasonal deviation: 25%
  - Nearby station agreement: 20%
  - Rainfall deficit context: 20%
"""
from datetime import timedelta
import json
import math
import statistics
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.groundwater import (
    DepletionResult,
    GroundwaterReading,
    GWStation,
    RainfallReading,
)

RULE_VERSION = "depletion-rules-v1.0"


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class GroundwaterDepletionEngine:
    def evaluate_station(
        self,
        db: Session,
        station: GWStation,
        window_days: int = 30,
        include_synthetic: bool = False,
        simulation_id: Optional[str] = None,
        persist: bool = True,
    ) -> Dict[str, Any]:
        stmt = select(GroundwaterReading).where(
            GroundwaterReading.station_id == station.id,
            GroundwaterReading.qc_status == "valid",
            GroundwaterReading.depth_m_bgl.is_not(None),
        )
        if simulation_id:
            stmt = stmt.where(GroundwaterReading.simulation_id == simulation_id)
        elif not include_synthetic:
            stmt = stmt.where(GroundwaterReading.is_synthetic == False)  # noqa: E712

        valid_readings = list(
            db.execute(stmt.order_by(GroundwaterReading.timestamp.asc())).scalars().all()
        )

        if len(valid_readings) < 4:
            result = {
                "station_id": station.id,
                "station_code": station.station_code,
                "station_name": station.name,
                "window_days": window_days,
                "depletion_status": "insufficient_data",
                "risk_score": None,
                "trend": "insufficient_data",
                "confidence": 0.0,
                "evidence": ["Fewer than 4 QC-approved observations available for trend assessment."],
                "limitations": "Insufficient QC-valid history; cannot classify depletion.",
                "window_changes_m": {},
                "rule_version": RULE_VERSION,
                "is_synthetic": bool(include_synthetic or simulation_id),
            }
            if persist:
                self._persist(db, station.id, result)
            return result

        latest = valid_readings[-1]
        latest_ts = latest.timestamp
        latest_depth = float(latest.depth_m_bgl)

        # Compute 7 / 30 / 90 / 180-day depth deltas ONLY when coverage supports them
        window_changes: Dict[str, Optional[float]] = {}
        for w in (7, 30, 90, 180):
            cutoff = latest_ts - timedelta(days=w)
            earlier_pts = [r for r in valid_readings if r.timestamp <= cutoff + timedelta(days=max(2, w // 10))]
            if earlier_pts and (latest_ts - valid_readings[0].timestamp).days >= max(3, int(w * 0.6)):
                # Compare median of earliest readings around cutoff vs recent 3 readings
                base_slice = [float(r.depth_m_bgl) for r in earlier_pts[-3:]]
                recent_slice = [float(r.depth_m_bgl) for r in valid_readings[-3:]]
                delta = statistics.mean(recent_slice) - statistics.mean(base_slice)
                window_changes[f"{w}d"] = round(delta, 3)
            else:
                window_changes[f"{w}d"] = None

        # Primary change metric: requested window or longest supported window
        primary_delta = window_changes.get(f"{window_days}d")
        if primary_delta is None:
            for key in ("30d", "7d", "90d"):
                if window_changes.get(key) is not None:
                    primary_delta = window_changes[key]
                    break
        if primary_delta is None:
            # Fallback to span of valid points when >= 4 points exist
            head_mean = statistics.mean([float(r.depth_m_bgl) for r in valid_readings[:2]])
            tail_mean = statistics.mean([float(r.depth_m_bgl) for r in valid_readings[-2:]])
            primary_delta = round(tail_mean - head_mean, 3)

        # Check monotonic / sustained deterioration across recent valid sequence
        recent_vals = [float(r.depth_m_bgl) for r in valid_readings[-min(8, len(valid_readings)):]]
        increasing_steps = sum(1 for i in range(1, len(recent_vals)) if recent_vals[i] > recent_vals[i - 1] + 0.02)
        sustained_ratio = increasing_steps / max(1, len(recent_vals) - 1)
        net_span_delta = round(float(valid_readings[-1].depth_m_bgl) - float(valid_readings[0].depth_m_bgl), 3)

        # Component 1 (35%): Sustained groundwater deterioration (m BGL increasing = deeper water table)
        if (primary_delta >= 1.8 and sustained_ratio >= 0.55) or (
            net_span_delta >= 1.5 and primary_delta >= 1.15 and sustained_ratio >= 0.75
        ):
            comp_deterioration = 35.0
        elif primary_delta >= 0.9 and sustained_ratio >= 0.45:
            comp_deterioration = 26.0
        elif primary_delta >= 0.35 and sustained_ratio >= 0.4:
            comp_deterioration = 16.0
        elif primary_delta > 0.15 and sustained_ratio >= 0.4:
            comp_deterioration = 8.0
        else:
            comp_deterioration = 0.0

        # Component 2 (25%): Historical / seasonal baseline deviation
        all_depths = [float(r.depth_m_bgl) for r in valid_readings]
        hist_mean = statistics.mean(all_depths)
        hist_std = statistics.stdev(all_depths) if len(all_depths) > 2 else 0.5
        z_dev = (latest_depth - hist_mean) / max(0.25, hist_std)
        if z_dev >= 1.5 or (net_span_delta >= 1.5 and sustained_ratio >= 0.75 and z_dev >= 1.2):
            comp_seasonal = 25.0
        elif z_dev >= 0.8:
            comp_seasonal = 16.0
        elif z_dev >= 0.3:
            comp_seasonal = 8.0
        else:
            comp_seasonal = 0.0

        # Component 3 (20%): Nearby station spatial agreement (within 40 km)
        nearby_declining = 0
        nearby_checked = 0
        if station.latitude is not None and station.longitude is not None:
            other_stations = list(
                db.execute(
                    select(GWStation).where(GWStation.id != station.id, GWStation.is_active == True)  # noqa: E712
                ).scalars().all()
            )
            for other in other_stations:
                if other.latitude is None or other.longitude is None:
                    continue
                if _haversine_km(station.latitude, station.longitude, other.latitude, other.longitude) <= 40.0:
                    o_reads = list(
                        db.execute(
                            select(GroundwaterReading)
                            .where(
                                GroundwaterReading.station_id == other.id,
                                GroundwaterReading.qc_status == "valid",
                                GroundwaterReading.is_synthetic == False,  # noqa: E712
                                GroundwaterReading.depth_m_bgl.is_not(None),
                            )
                            .order_by(GroundwaterReading.timestamp.desc())
                            .limit(8)
                        ).scalars().all()
                    )
                    if len(o_reads) >= 4:
                        nearby_checked += 1
                        o_newest = statistics.mean([float(x.depth_m_bgl) for x in o_reads[:2]])
                        o_older = statistics.mean([float(x.depth_m_bgl) for x in o_reads[-2:]])
                        if (o_newest - o_older) >= 0.25:
                            nearby_declining += 1

        if nearby_checked > 0 and nearby_declining / nearby_checked >= 0.5:
            comp_nearby = 20.0
        elif nearby_declining >= 1:
            comp_nearby = 12.0
        else:
            comp_nearby = 0.0

        # Component 4 (20%): Rainfall deficit context (last 30 days)
        rain_cutoff = latest_ts - timedelta(days=30)
        rain_rows = list(
            db.execute(
                select(RainfallReading).where(
                    RainfallReading.station_id == station.id,
                    RainfallReading.date >= rain_cutoff,
                    RainfallReading.date <= latest_ts,
                )
            ).scalars().all()
        )
        total_rain_30d = sum(float(r.rainfall_mm) for r in rain_rows) if rain_rows else None
        if total_rain_30d is not None:
            if total_rain_30d < 15.0:
                comp_rainfall = 20.0
            elif total_rain_30d < 45.0:
                comp_rainfall = 12.0
            else:
                comp_rainfall = 0.0
        else:
            comp_rainfall = 0.0

        risk_score = round(comp_deterioration + comp_seasonal + comp_nearby + comp_rainfall, 1)

        # Safeguard: if valid depth shows zero sustained worsening, keep station strictly 'normal' (<30)
        if comp_deterioration <= 0.0:
            risk_score = min(risk_score, 24.0)

        if risk_score >= 75.0:
            depletion_status = "critical"
        elif risk_score >= 52.0:
            depletion_status = "warning"
        elif risk_score >= 30.0:
            depletion_status = "watch"
        else:
            depletion_status = "normal"

        if primary_delta >= 0.25 and sustained_ratio >= 0.4:
            trend = "declining"
        elif primary_delta <= -0.25:
            trend = "recovering"
        else:
            trend = "stable"

        evidence: List[str] = []
        if comp_deterioration > 0:
            evidence.append(
                f"Depth-to-water deepened by {primary_delta:+.2f} m BGL across {len(valid_readings)} valid readings "
                f"({int(sustained_ratio * 100)}% rising-depth intervals)."
            )
        else:
            evidence.append(f"No sustained depth worsening detected (net delta {primary_delta:+.2f} m BGL).")

        if comp_seasonal > 0:
            evidence.append(
                f"Current depth ({latest_depth:.2f} m BGL) is {z_dev:+.2f}σ deeper than station historical mean ({hist_mean:.2f} m)."
            )
        if nearby_checked > 0:
            evidence.append(
                f"Spatial cross-check: {nearby_declining}/{nearby_checked} nearby stations (<40 km) show concurrent deepening."
            )
        if total_rain_30d is not None:
            evidence.append(f"30-day cumulative rainfall context: {total_rain_30d:.1f} mm.")

        confidence = round(
            min(0.95, 0.45 + 0.01 * min(30, len(valid_readings)) + (0.12 if nearby_checked > 0 else 0.0) + (0.08 if total_rain_30d is not None else 0.0)),
            2,
        )

        limitations = (
            "Prototype rule weights (35/25/20/20) evaluate valid observations only; "
            "results represent investigation candidates rather than official CGWB resource declarations."
        )

        result = {
            "station_id": station.id,
            "station_code": station.station_code,
            "station_name": station.name,
            "window_days": window_days,
            "latest_depth_m_bgl": round(latest_depth, 3),
            "latest_timestamp": latest_ts.isoformat(),
            "valid_reading_count": len(valid_readings),
            "depletion_status": depletion_status,
            "risk_score": risk_score,
            "trend": trend,
            "confidence": confidence,
            "evidence": evidence,
            "score_breakdown": {
                "sustained_deterioration_35": comp_deterioration,
                "seasonal_deviation_25": comp_seasonal,
                "nearby_agreement_20": comp_nearby,
                "rainfall_deficit_20": comp_rainfall,
            },
            "window_changes_m": window_changes,
            "rainfall_30d_mm": round(total_rain_30d, 1) if total_rain_30d is not None else None,
            "limitations": limitations,
            "rule_version": RULE_VERSION,
            "is_synthetic": bool(include_synthetic or simulation_id),
        }
        if persist:
            self._persist(db, station.id, result)
        return result

    def _persist(self, db: Session, station_id: str, result: Dict[str, Any]) -> None:
        db.add(
            DepletionResult(
                station_id=station_id,
                window_days=result["window_days"],
                depletion_status=result["depletion_status"],
                risk_score=result["risk_score"],
                trend=result["trend"],
                confidence=result["confidence"],
                evidence_json=json.dumps({
                    "evidence": result["evidence"],
                    "score_breakdown": result.get("score_breakdown", {}),
                    "window_changes_m": result.get("window_changes_m", {}),
                }),
                limitations=result.get("limitations"),
                rule_version=RULE_VERSION,
                is_synthetic=result.get("is_synthetic", False),
            )
        )
        db.commit()
