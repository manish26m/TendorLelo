"""
Alerts router — create alert rules, list active alerts, WebSocket stream.
"""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel
from typing import Optional

from database.mongo import get_db
from auth import get_current_user
import redis.asyncio as aioredis
from config import settings

router = APIRouter()


class AlertRule(BaseModel):
    name: str
    sectors: list[str] = []
    states: list[str] = []
    min_budget_inr: Optional[float] = None
    min_score: float = 50.0
    channels: list[str] = ["in-app"]   # in-app | email | whatsapp | sms
    competitor_watchlist: list[str] = []
    active: bool = True


@router.post("/")
async def create_alert(
    rule: AlertRule,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Create a smart alert rule for the current user."""
    doc = {
        **rule.model_dump(),
        "user_id": current_user["user_id"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    result = await db.user_alerts.insert_one(doc)
    return {"id": str(result.inserted_id), "status": "created"}


@router.get("/")
async def list_alerts(
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """List all alert rules for the current user."""
    cursor = db.user_alerts.find({"user_id": current_user["user_id"]})
    alerts = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        alerts.append(doc)
    return alerts


@router.delete("/{alert_id}")
async def delete_alert(
    alert_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    from bson import ObjectId
    result = await db.user_alerts.delete_one(
        {"_id": ObjectId(alert_id), "user_id": current_user["user_id"]}
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"status": "deleted"}


# ─── WebSocket for real-time alerts ──────────────────────────────

@router.websocket("/ws/{user_id}")
async def alert_websocket(websocket: WebSocket, user_id: str):
    """
    Real-time alert stream via Redis Pub/Sub.
    Client subscribes to their personal channel.
    """
    await websocket.accept()
    r = await aioredis.from_url(settings.REDIS_URL)
    pubsub = r.pubsub()
    channel = f"alerts:{user_id}"
    await pubsub.subscribe(channel)

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode()
                await websocket.send_text(data)
    except WebSocketDisconnect:
        await pubsub.unsubscribe(channel)
        await r.aclose()
