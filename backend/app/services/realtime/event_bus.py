"""Thread-safe in-memory EventBus broadcasting real-time DB changes via Server-Sent Events (SSE)."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any, Deque, Dict, List, Tuple
import uuid


class TransmissionEventBus:
    def __init__(self, history_limit: int = 40) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._history: Deque[Dict[str, Any]] = deque(maxlen=history_limit)

    def subscribe(self) -> Tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        with self._lock:
            self._subscribers.append((loop, q))
        return loop, q

    def unsubscribe(self, sub: Tuple[asyncio.AbstractEventLoop, asyncio.Queue]) -> None:
        with self._lock:
            try:
                self._subscribers.remove(sub)
            except ValueError:
                pass

    def recent_events(self, limit: int = 25) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._history)
        return list(reversed(items[-limit:]))

    def publish(
        self,
        entity: str,
        action: str,
        payload: Dict[str, Any] | None = None,
        *,
        actor_role: str | None = None,
    ) -> Dict[str, Any]:
        evt = {
            "id": uuid.uuid4().hex[:12],
            "entity": entity,
            "action": action,
            "actor_role": actor_role or "system",
            "data": payload or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._history.append(evt)
            subs = list(self._subscribers)

        for loop, q in subs:
            try:
                if loop.is_closed():
                    continue
                loop.call_soon_threadsafe(self._safe_put, q, evt)
            except Exception:
                pass
        return evt

    @staticmethod
    def _safe_put(q: asyncio.Queue, evt: Dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(evt)
        except asyncio.QueueFull:
            pass


event_bus = TransmissionEventBus()
