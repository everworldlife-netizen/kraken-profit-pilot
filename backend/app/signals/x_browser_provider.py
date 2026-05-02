"""
X Browser Bridge Provider.

Reads real tweets that Chrome's X page POSTs to /api/internal/x_push.
The Chrome page runs a setInterval that fetches SearchTimeline (with its
native X-Client-Transaction-Id header) and POSTs the raw tweet texts here
every 5 minutes.  This provider reads from the in-memory buffer on every
poll cycle and converts the texts into XSignal objects exactly as the
twikit provider did.

Falls back gracefully to cached signals while the buffer is empty or stale.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from app.models.schemas import XSignal
from app.signals.sentiment import classify_text
from app.signals.x_provider_base import XProviderBase
from app.signals.x_score import calculate_x_score
from app.api.routes_x_bridge import get_tweets_for_pair

logger = logging.getLogger(__name__)

# How long to cache signals between Chrome pushes (should be < STALE_AFTER in routes_x_bridge)
_CACHE_TTL = 360  # 6 minutes
_cache: dict[str, tuple[float, XSignal]] = {}  # pair --- (ts, signal)


def _tweets_to_signal(pair: str, tweets: list[str]) -> XSignal:
    """Convert a list of raw tweet strings into a scored XSignal."""
    posts: list[dict[str, Any]] = []
    for text in tweets:
        if not text.strip():
            continue
        sentiment = classify_text(text)
        if sentiment.get("spam"):
            continue
        # Rough credibility proxy: longer tweets tend to be more substantive
        credibility = min(90, 40 + min(len(text.split()), 25) * 2)
        posts.append({"text": text, "credibility": credibility, "engagement": 60})

    if not posts:
        posts = [{"text": "neutral crypto market", "credibility": 40, "engagement": 30}]

    scored = calculate_x_score(posts)
    return XSignal(
        pair=pair,
        score=scored["score"],
        state=scored["state"],
        risk_alert=scored["risk_alert"],
        reason=scored["reason"],
        provider="x_browser",
        provider_mock=False,
    )


class XBrowserBridgeProvider(XProviderBase):
    """
    Uses tweets pushed from Chrome's X page via the browser bridge endpoint.
    Provides real X/Twitter sentiment without requiring twikit or API keys.
    """

    provider_name = "x_browser"
    live_feed = True

    def __init__(self) -> None:
        self._fallback_signals: list[XSignal] = []

    async def latest(self, pairs: list[str]) -> list[XSignal]:
        results: list[XSignal] = []
        now = time.monotonic()

        for pair in pairs:
            # Return still-fresh cached signal
            if pair in _cache:
                ts, sig = _cache[pair]
                if now - ts < _CACHE_TTL:
                    results.append(sig)
                    continue

            # Check the bridge buffer for fresh tweets
            tweets = get_tweets_for_pair(pair)
            if tweets:
                sig = _tweets_to_signal(pair, tweets)
                _cache[pair] = (now, sig)
                results.append(sig)
                logger.info(
                    "XBrowser: %s --- scored %d tweet(s) --- score=%.2f state=%s",
                    pair, len(tweets), sig.score, sig.state,
                )
            else:
                # Buffer empty/stale --- return last known signal if we have one
                if pair in _cache:
                    _, sig = _cache[pair]
                    results.append(sig)
                    logger.debug("XBrowser: %s --- buffer stale, using cached signal", pair)
                else:
                    # No data at all yet - neutral placeholder with mock flag so it cannot
                    # influence profit scoring until real browser data arrives.
                    placeholder = XSignal(
                        pair=pair,
                        score=50.0,
                        state="neutral",
                        risk_alert=False,
                        reason="Waiting for Chrome bridge to push first batch of tweets",
                        provider="x_browser",
                        provider_mock=True,
                    )
                    results.append(placeholder)
                    logger.info("XBrowser: %s --- waiting for first tweet push from Chrome", pair)

        return results
