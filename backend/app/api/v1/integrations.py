"""
Integrations & API Key Management endpoints for JalNetra 2.0.
Safely exposes configuration status (with masked secret hints, never plaintext keys)
and allows persisting API keys / integration settings into backend/.env at runtime.
"""
import logging
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.paths import get_repo_root
from app.services.iot import serial_reader_worker
from app.services.telegram import telegram_bot_service
from app.services.telegram.alert_broadcaster import telegram_alert_broadcaster

logger = logging.getLogger("jalnetra.api.integrations")
router = APIRouter(prefix="/integrations", tags=["Integrations"])


def _mask_secret(value: str) -> Optional[str]:
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if len(cleaned) <= 8:
        return "•" * len(cleaned)
    return f"{cleaned[:4]}••••{cleaned[-4:]}"


def _env_file_path() -> Path:
    return get_repo_root() / "backend" / ".env"


def _upsert_env_vars(updates: Dict[str, str]) -> None:
    """Update or append key=value pairs in backend/.env while preserving comments."""
    env_path = _env_file_path()
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: List[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            val = remaining.pop(key)
            new_lines.append(f"{key}={val}")
        else:
            new_lines.append(line)

    if remaining:
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        for key, val in remaining.items():
            new_lines.append(f"{key}={val}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


class IntegrationServiceStatus(BaseModel):
    id: str
    name: str
    category: str
    enabled: bool
    configured: bool
    connected: Optional[bool] = None
    requires_key: bool
    key_env_var: Optional[str] = None
    masked_key: Optional[str] = None
    provider: str
    details: str
    meta: Dict[str, str] = Field(default_factory=dict)


class IntegrationsStatusResponse(BaseModel):
    services: List[IntegrationServiceStatus]
    missing_required_keys: List[str]
    env_file: str


class IntegrationsConfigUpdateRequest(BaseModel):
    # OpenAI
    ai_enabled: Optional[bool] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    # Telegram
    telegram_enabled: Optional[bool] = None
    telegram_bot_token: Optional[str] = None
    telegram_bot_username: Optional[str] = None
    telegram_allowed_chat_ids: Optional[str] = None
    # IoT Serial
    iot_enabled: Optional[bool] = None
    iot_serial_port: Optional[str] = None
    iot_target_water_body_name: Optional[str] = None
    # Optional / Future provider keys
    weather_api_key: Optional[str] = None
    weather_provider: Optional[str] = None
    sentinel_client_id: Optional[str] = None
    sentinel_client_secret: Optional[str] = None
    gee_project_id: Optional[str] = None


def _build_status() -> IntegrationsStatusResponse:
    tg_status = telegram_bot_service.get_status()
    openai_configured = bool(settings.OPENAI_API_KEY.strip())
    telegram_configured = bool(settings.TELEGRAM_BOT_TOKEN.strip())

    services = [
        IntegrationServiceStatus(
            id="openai",
            name="OpenAI Environmental Assistant",
            category="AI Synthesis",
            enabled=settings.AI_ENABLED,
            configured=openai_configured and settings.AI_ENABLED,
            connected=openai_configured and settings.AI_ENABLED,
            requires_key=True,
            key_env_var="OPENAI_API_KEY",
            masked_key=_mask_secret(settings.OPENAI_API_KEY),
            provider="OpenAI API",
            details=(
                f"Configured with model {settings.OPENAI_MODEL}"
                if openai_configured
                else "Add OPENAI_API_KEY to enable natural-language water-body & spectral analysis."
            ),
            meta={"model": settings.OPENAI_MODEL},
        ),
        IntegrationServiceStatus(
            id="telegram",
            name="Telegram Bot & Alert Broadcaster",
            category="Messaging & Alerts",
            enabled=settings.TELEGRAM_ENABLED,
            configured=telegram_configured and settings.TELEGRAM_ENABLED,
            connected=tg_status.connected,
            requires_key=True,
            key_env_var="TELEGRAM_BOT_TOKEN",
            masked_key=_mask_secret(settings.TELEGRAM_BOT_TOKEN),
            provider="Telegram Bot API",
            details=(
                f"Connected as @{tg_status.bot_username}"
                if tg_status.connected
                else (
                    "Token saved; awaiting connection."
                    if telegram_configured
                    else "Add TELEGRAM_BOT_TOKEN from @BotFather to enable bot queries and live alerts."
                )
            ),
            meta={
                "bot_username": tg_status.bot_username or settings.TELEGRAM_BOT_USERNAME,
                "allowed_chat_ids": settings.TELEGRAM_ALLOWED_CHAT_IDS,
            },
        ),
        IntegrationServiceStatus(
            id="weather",
            name="Open-Meteo Weather & Water Trend",
            category="Meteorology",
            enabled=True,
            configured=True,
            connected=True,
            requires_key=False,
            provider="Open-Meteo",
            details="Active out of the box (7-day precipitation, ET0, and water-level trend). No API key required.",
            meta={"optional_provider": settings.WEATHER_PROVIDER or "open-meteo"},
        ),
        IntegrationServiceStatus(
            id="satellite",
            name="Sentinel-2 L2A Satellite Imagery",
            category="Remote Sensing",
            enabled=True,
            configured=True,
            connected=True,
            requires_key=False,
            provider="AWS Earth Search STAC",
            details=f"Active via public STAC catalog ({settings.SATELLITE_COLLECTION}). No AWS credentials required.",
            meta={"stac_url": settings.SATELLITE_STAC_URL},
        ),
        IntegrationServiceStatus(
            id="discovery",
            name="Global Water-Body Discovery",
            category="Geospatial",
            enabled=settings.WATERBODY_DISCOVERY_ENABLED,
            configured=settings.WATERBODY_DISCOVERY_ENABLED,
            connected=settings.WATERBODY_DISCOVERY_ENABLED,
            requires_key=False,
            provider="OpenStreetMap / Overpass",
            details="Active out of the box for searching lakes, reservoirs, and river polygons worldwide.",
            meta={"provider": settings.WATERBODY_DISCOVERY_PROVIDER},
        ),
        IntegrationServiceStatus(
            id="iot",
            name="ESP32 IoT Physical Telemetry",
            category="Hardware Sensors",
            enabled=settings.IOT_ENABLED,
            configured=settings.IOT_ENABLED,
            connected=serial_reader_worker.service.get_status().connected,
            requires_key=False,
            provider="USB Serial (pyserial)",
            details=(
                f"Listening on {settings.IOT_SERIAL_PORT} @ {settings.IOT_SERIAL_BAUDRATE} baud for {settings.IOT_TARGET_WATER_BODY_NAME}."
                if settings.IOT_ENABLED
                else "IoT serial listener is disabled."
            ),
            meta={
                "serial_port": settings.IOT_SERIAL_PORT,
                "baudrate": str(settings.IOT_SERIAL_BAUDRATE),
                "target_water_body_name": settings.IOT_TARGET_WATER_BODY_NAME,
            },
        ),
        IntegrationServiceStatus(
            id="optional_eo",
            name="Optional Cloud EO & Weather Keys",
            category="Future Providers",
            enabled=bool(settings.SENTINEL_CLIENT_ID or settings.GEE_PROJECT_ID or settings.WEATHER_API_KEY),
            configured=bool(settings.SENTINEL_CLIENT_ID and settings.SENTINEL_CLIENT_SECRET)
            or bool(settings.GEE_PROJECT_ID),
            connected=None,
            requires_key=False,
            key_env_var="SENTINEL_CLIENT_ID / GEE_PROJECT_ID / WEATHER_API_KEY",
            masked_key=_mask_secret(settings.SENTINEL_CLIENT_ID or settings.GEE_PROJECT_ID or settings.WEATHER_API_KEY),
            provider="Copernicus / GEE / Custom Weather",
            details="Optional credentials reserved for Copernicus Sentinel Hub, Google Earth Engine, or paid weather APIs.",
            meta={
                "sentinel_client_id_set": str(bool(settings.SENTINEL_CLIENT_ID.strip())).lower(),
                "sentinel_client_secret_set": str(bool(settings.SENTINEL_CLIENT_SECRET.strip())).lower(),
                "gee_project_id": settings.GEE_PROJECT_ID,
                "weather_api_key_set": str(bool(settings.WEATHER_API_KEY.strip())).lower(),
            },
        ),
    ]

    missing: List[str] = []
    if not openai_configured:
        missing.append("OPENAI_API_KEY")
    if not telegram_configured:
        missing.append("TELEGRAM_BOT_TOKEN")

    return IntegrationsStatusResponse(
        services=services,
        missing_required_keys=missing,
        env_file=str(_env_file_path()),
    )


@router.get(
    "/status",
    response_model=IntegrationsStatusResponse,
    summary="Get configuration status for all JalNetra integrations and API keys",
)
def get_integrations_status() -> IntegrationsStatusResponse:
    return _build_status()


@router.post(
    "/config",
    response_model=IntegrationsStatusResponse,
    summary="Update integration settings and API keys in backend/.env and reload live services",
)
async def update_integrations_config(
    payload: IntegrationsConfigUpdateRequest,
) -> IntegrationsStatusResponse:
    env_updates: Dict[str, str] = {}
    telegram_changed = False
    iot_changed = False

    def _clean(val: str) -> str:
        return val.replace("\r", "").replace("\n", "").strip()

    if payload.ai_enabled is not None:
        settings.AI_ENABLED = payload.ai_enabled
        env_updates["AI_ENABLED"] = "true" if payload.ai_enabled else "false"

    if payload.openai_api_key is not None:
        cleaned = _clean(payload.openai_api_key)
        settings.OPENAI_API_KEY = cleaned
        env_updates["OPENAI_API_KEY"] = cleaned

    if payload.openai_model is not None and _clean(payload.openai_model):
        model = _clean(payload.openai_model)
        settings.OPENAI_MODEL = model
        env_updates["OPENAI_MODEL"] = model

    if payload.telegram_enabled is not None:
        settings.TELEGRAM_ENABLED = payload.telegram_enabled
        env_updates["TELEGRAM_ENABLED"] = "true" if payload.telegram_enabled else "false"
        telegram_changed = True

    if payload.telegram_bot_token is not None:
        cleaned = _clean(payload.telegram_bot_token)
        settings.TELEGRAM_BOT_TOKEN = cleaned
        env_updates["TELEGRAM_BOT_TOKEN"] = cleaned
        telegram_changed = True

    if payload.telegram_bot_username is not None and _clean(payload.telegram_bot_username):
        uname = _clean(payload.telegram_bot_username).lstrip("@")
        settings.TELEGRAM_BOT_USERNAME = uname
        env_updates["TELEGRAM_BOT_USERNAME"] = uname
        telegram_changed = True

    if payload.telegram_allowed_chat_ids is not None:
        cids = _clean(payload.telegram_allowed_chat_ids)
        settings.TELEGRAM_ALLOWED_CHAT_IDS = cids
        env_updates["TELEGRAM_ALLOWED_CHAT_IDS"] = cids

    if payload.iot_enabled is not None:
        settings.IOT_ENABLED = payload.iot_enabled
        env_updates["IOT_ENABLED"] = "true" if payload.iot_enabled else "false"
        iot_changed = True

    if payload.iot_serial_port is not None and _clean(payload.iot_serial_port):
        port = _clean(payload.iot_serial_port)
        settings.IOT_SERIAL_PORT = port
        env_updates["IOT_SERIAL_PORT"] = port
        iot_changed = True

    if payload.iot_target_water_body_name is not None and _clean(payload.iot_target_water_body_name):
        target = _clean(payload.iot_target_water_body_name)
        settings.IOT_TARGET_WATER_BODY_NAME = target
        env_updates["IOT_TARGET_WATER_BODY_NAME"] = target

    if payload.weather_api_key is not None:
        wkey = _clean(payload.weather_api_key)
        settings.WEATHER_API_KEY = wkey
        env_updates["WEATHER_API_KEY"] = wkey

    if payload.weather_provider is not None:
        wprov = _clean(payload.weather_provider)
        settings.WEATHER_PROVIDER = wprov
        env_updates["WEATHER_PROVIDER"] = wprov

    if payload.sentinel_client_id is not None:
        sid = _clean(payload.sentinel_client_id)
        settings.SENTINEL_CLIENT_ID = sid
        env_updates["SENTINEL_CLIENT_ID"] = sid

    if payload.sentinel_client_secret is not None:
        ssec = _clean(payload.sentinel_client_secret)
        settings.SENTINEL_CLIENT_SECRET = ssec
        env_updates["SENTINEL_CLIENT_SECRET"] = ssec

    if payload.gee_project_id is not None:
        gee = _clean(payload.gee_project_id)
        settings.GEE_PROJECT_ID = gee
        env_updates["GEE_PROJECT_ID"] = gee

    if env_updates:
        _upsert_env_vars(env_updates)
        logger.info("Updated %d configuration keys in backend/.env", len(env_updates))

    if telegram_changed:
        try:
            await telegram_bot_service.stop()
            telegram_bot_service.client.reconfigure(settings.TELEGRAM_BOT_TOKEN)
            telegram_alert_broadcaster.client.reconfigure(settings.TELEGRAM_BOT_TOKEN)
            await telegram_bot_service.start()
        except Exception as exc:
            logger.warning("Failed to restart Telegram service after config update: %s", exc)

    if iot_changed:
        try:
            serial_reader_worker.stop()
            serial_reader_worker._unavailable_logged = False
            if settings.IOT_ENABLED:
                serial_reader_worker.start()
        except Exception as exc:
            logger.warning("Failed to reload IoT serial reader after config update: %s", exc)

    return _build_status()
