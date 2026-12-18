"""Celery application with fast Redis socket check and synchronous fallback."""

import socket
from urllib.parse import urlparse

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "aquasentinel",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_soft_time_limit=45,
)


def is_broker_available(timeout_sec: float = 0.15) -> bool:
    """Fast socket probe so local/60s evaluation never stalls if Redis is down."""
    try:
        parsed = urlparse(settings.CELERY_BROKER_URL)
        host = parsed.hostname or "localhost"
        port = parsed.port or 6379
        with socket.create_connection((host, port), timeout=timeout_sec):
            return True
    except OSError:
        return False
