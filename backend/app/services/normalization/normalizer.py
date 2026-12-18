"""Flexible payload & unit/datum normalizer for heterogeneous DWLR streams and CSVs."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from app.schemas.telemetry import NormalizedReading

IST = timezone(timedelta(hours=5, minutes=30))

STATION_ALIASES = ("station_id", "station_code", "dwlr_id", "station", "well_id", "site_id", "deviceId", "device_id")
TIME_ALIASES = ("timestamp", "datetime", "date_time", "observed_at", "recorded_at", "Data Time", "date", "Date")
DEPTH_ALIASES = (
    "water_level_depth_m",
    "depth_m_bgl",
    "depth_below_ground_m",
    "water_level",
    "groundwater_level",
    "water_depth",
    "depth_mbgl",
    "gw_level",
    "Data Value",
    "waterLevel",
    "wl_m",
)
ELEVATION_ALIASES = ("water_level_asl_m", "water_elevation_m", "wl_elevation_m", "rl_m", "head_m_asl")
DISCHARGE_ALIASES = ("discharge_lps", "discharge", "pumping_lps", "flow_lps", "discharge_m3_hr")


def _first_present(payload: Dict[str, Any], keys: tuple[str, ...]) -> tuple[Optional[str], Any]:
    lower_map = {str(k).strip().lower(): k for k in payload.keys()}
    for k in keys:
        if k in payload and payload[k] is not None and str(payload[k]).strip() != "":
            return k, payload[k]
        lk = k.lower()
        if lk in lower_map:
            orig = lower_map[lk]
            if payload[orig] is not None and str(payload[orig]).strip() != "":
                return orig, payload[orig]
    return None, None


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, str):
        s = val.strip()
        if s == "" or s.lower() in {"na", "n/a", "null", "none", "nan", "-"}:
            return None
        val = s
    try:
        f = float(val)
        return f
    except (ValueError, TypeError):
        return None


def _safe_int(val: Any) -> Optional[int]:
    f = _safe_float(val)
    if f is None or math.isnan(f) or math.isinf(f):
        return None
    return int(round(f))


def parse_timestamp_utc(raw_ts: Any, default_tz: str = "UTC") -> datetime:
    if isinstance(raw_ts, datetime):
        dt = raw_ts
    else:
        s = str(raw_ts).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = None
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            for fmt in (
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%d-%m-%Y %H:%M:%S",
                "%d-%m-%Y %H:%M",
                "%d/%m/%Y %H:%M:%S",
                "%d/%m/%Y %H:%M",
                "%Y-%m-%d",
                "%d-%m-%Y",
            ):
                try:
                    dt = datetime.strptime(s, fmt)
                    break
                except ValueError:
                    continue
        if dt is None:
            raise ValueError(f"Unrecognized timestamp format: {raw_ts!r}")

    if dt.tzinfo is None:
        tz_upper = default_tz.strip().upper()
        if tz_upper in {"IST", "ASIA/KOLKATA", "+05:30"}:
            dt = dt.replace(tzinfo=IST)
        elif tz_upper == "UTC":
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.replace(tzinfo=ZoneInfo(default_tz))
    return dt.astimezone(timezone.utc)


def normalize_unit_to_m_bgl(
    raw_val: Optional[float],
    unit: str,
    datum_m_asl: Optional[float] = None,
) -> tuple[Optional[float], Optional[float], list[str]]:
    """Convert raw water-level value into meters below ground level (m_bgl) without confusing elevation."""
    warnings: list[str] = []
    if raw_val is None or math.isnan(raw_val) or math.isinf(raw_val):
        return raw_val, None, warnings

    u = unit.strip().lower()
    # Keep sentinel values untouched so Layer-1 QC catches them explicitly
    if raw_val in {-999.0, -9999.0, 999.0, 9999.0, -99.9}:
        return raw_val, None, warnings

    if u in {"m_bgl", "mbgl", "m", "meter", "meters", ""}:
        asl = round(datum_m_asl - raw_val, 4) if datum_m_asl is not None else None
        return raw_val, asl, warnings
    if u in {"cm_bgl", "cm"}:
        converted = raw_val / 100.0
        warnings.append(f"Converted unit from {unit} to m_bgl (/100)")
        asl = round(datum_m_asl - converted, 4) if datum_m_asl is not None else None
        return converted, asl, warnings
    if u in {"ft_bgl", "ft", "feet"}:
        converted = raw_val * 0.3048
        warnings.append(f"Converted unit from {unit} to m_bgl (*0.3048)")
        asl = round(datum_m_asl - converted, 4) if datum_m_asl is not None else None
        return converted, asl, warnings
    if u in {"m_asl", "asl", "rl_m", "elevation_m"}:
        if datum_m_asl is None:
            warnings.append("Water-level elevation provided (m_asl) without station datum_m; cannot safely convert to m_bgl")
            return None, raw_val, warnings
        depth = datum_m_asl - raw_val
        warnings.append(f"Converted elevation {raw_val} m_asl using station datum {datum_m_asl}m -> {depth:.3f} m_bgl")
        return depth, raw_val, warnings

    warnings.append(f"Unrecognized unit '{unit}'; passing raw value through for QC inspection")
    return raw_val, None, warnings


def normalize_discharge_to_lps(val: Optional[float], unit: str) -> Optional[float]:
    if val is None or math.isnan(val) or math.isinf(val):
        return None
    u = unit.strip().lower()
    if u in {"lps", "l/s", ""}:
        return val
    if u in {"m3/hr", "m3_hr", "m3/h"}:
        return val * 1000.0 / 3600.0
    if u in {"m3/day", "m3_day"}:
        return val * 1000.0 / 86400.0
    if u in {"cumec", "m3/s"}:
        return val * 1000.0
    return val


def normalize_payload(
    raw_payload: Dict[str, Any],
    *,
    default_source: str = "stream_api",
    default_timezone: str = "UTC",
    station_datum_m: Optional[float] = None,
) -> NormalizedReading:
    """Normalize an arbitrary DWLR JSON/CSV row into canonical UTC + m_bgl schema."""
    payload = dict(raw_payload)
    meta = dict(payload.get("metadata") or {}) if isinstance(payload.get("metadata"), dict) else {}

    _, st_val = _first_present(payload, STATION_ALIASES)
    station_code = str(st_val).strip() if st_val is not None else ""
    if not station_code:
        raise ValueError("Missing required station identifier (station_id / station_code / dwlr_id)")

    _, ts_val = _first_present(payload, TIME_ALIASES)
    if ts_val is None:
        raise ValueError(f"Missing required timestamp for station {station_code}")

    tz_hint = str(meta.get("timezone") or payload.get("timezone") or default_timezone)
    ts_utc = parse_timestamp_utc(ts_val, default_tz=tz_hint)

    depth_key, depth_val_raw = _first_present(payload, DEPTH_ALIASES)
    elev_key, elev_val_raw = _first_present(payload, ELEVATION_ALIASES)

    unit = str(meta.get("unit") or payload.get("unit") or ("m_asl" if (depth_val_raw is None and elev_val_raw is not None) else "m_bgl"))
    datum = _safe_float(meta.get("datum_m") or payload.get("datum_m") or station_datum_m)

    raw_numeric = _safe_float(depth_val_raw if depth_val_raw is not None else elev_val_raw)
    depth_m_bgl, wl_asl, norm_warnings = normalize_unit_to_m_bgl(raw_numeric, unit, datum)
    if elev_val_raw is not None and wl_asl is None:
        wl_asl = _safe_float(elev_val_raw)

    dis_key, dis_val = _first_present(payload, DISCHARGE_ALIASES)
    dis_unit = str(meta.get("discharge_unit") or payload.get("discharge_unit") or ("m3/hr" if dis_key == "discharge_m3_hr" else "lps"))
    discharge_lps = normalize_discharge_to_lps(_safe_float(dis_val), dis_unit)

    _, batt_val = _first_present(payload, ("battery_voltage", "battery", "batt_volt", "batt"))
    _, csq_val = _first_present(payload, ("signal_csq", "signal_strength", "csq", "rssi_csq"))
    _, temp_val = _first_present(payload, ("temperature_c", "temperature", "temp_c", "temp"))
    _, rain_val = _first_present(payload, ("rainfall_mm", "rainfall", "rain_mm", "rain"))
    _, et_val = _first_present(payload, ("evapotranspiration_mm", "et_mm", "et"))

    source = str(payload.get("source") or default_source)
    canonical_for_hash = {
        "station_code": station_code,
        "ts": ts_utc.isoformat(),
        "raw_value": raw_numeric,
        "unit": unit,
        "discharge_lps": discharge_lps,
        "source": source,
    }
    payload_hash = hashlib.sha256(json.dumps(canonical_for_hash, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    return NormalizedReading(
        station_code=station_code,
        timestamp_utc=ts_utc,
        raw_value=raw_numeric,
        raw_unit=unit,
        depth_m_bgl=depth_m_bgl,
        water_level_asl_m=wl_asl,
        discharge_lps=discharge_lps,
        battery_voltage=_safe_float(batt_val),
        signal_csq=_safe_int(csq_val),
        temperature_c=_safe_float(temp_val),
        rainfall_mm=_safe_float(rain_val),
        evapotranspiration_mm=_safe_float(et_val),
        source=source,
        payload_hash=payload_hash,
        raw_payload=payload,
        metadata=meta,
        normalization_warnings=norm_warnings,
    )
