"""Real-time SSE event stream & recent cross-dashboard transmission log."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.services.realtime.event_bus import event_bus

router = APIRouter(prefix="/events", tags=["Real-Time Cross-Dashboard Stream"])


@router.get("/recent")
def get_recent_transmissions(limit: int = Query(default=25, le=50)):
    return {"events": event_bus.recent_events(limit=limit)}


@router.get("/stream")
async def stream_transmissions():
    sub = event_bus.subscribe()
    _, queue = sub

    async def event_generator():
        try:
            yield f"event: connected\ndata: {json.dumps({'status': 'connected'})}\n\n"
            while True:
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: transmission\ndata: {json.dumps(evt)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(sub)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
