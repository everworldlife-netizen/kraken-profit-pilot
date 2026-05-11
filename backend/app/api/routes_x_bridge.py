"""
Browser-bridge ingest endpoint.

The Chrome X page runs a setInterval that fetches SearchTimeline and POSTs
the raw tweet texts here every 5 minutes.  The XBrowserBridgeProvider reads
from the in-memory buffer on every poll cycle.
"""
from __future__ import annotations

import secrets
import time
from typing import Any
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from app.config import get_settings

router = APIRouter(prefix="/api/internal", tags=["x-bridge"])

# In-memory buffer: pair --- {"tweets": [...], "ts": epoch}
_tweet_buffer: dict[str, dict[str, Any]] = {}

STALE_AFTER = 600   # 10 minutes --- treat buffer as expired after this


class TweetPush(BaseModel):
    pair: str
    tweets: list[str]


@router.post("/x_push")
async def x_push(body: TweetPush, x_bridge_token: str = Header(default="")):
    settings = get_settings()
    if settings.x_provider == "x_browser":
        # Browser-bridge provider requires a configured token — always.
        if not settings.x_bridge_token:
            raise HTTPException(status_code=503, detail="X_BRIDGE_TOKEN is not configured. Set it in .env.")
        if not secrets.compare_digest(x_bridge_token, settings.x_bridge_token):
            raise HTTPException(status_code=403, detail="X bridge token is missing or invalid.")
    _tweet_buffer[body.pair] = {
        "tweets": body.tweets,
        "ts": time.time(),
    }
    return {"ok": True, "pair": body.pair, "count": len(body.tweets)}


def get_tweets_for_pair(pair: str) -> list[str] | None:
    """Return buffered tweets if fresh, else None (caller falls back to mock)."""
    entry = _tweet_buffer.get(pair)
    if not entry:
        return None
    if time.time() - entry["ts"] > STALE_AFTER:
        return None
    return entry["tweets"]
