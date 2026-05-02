"""
CryptoNews signal provider — uses CryptoCompare's free public news API.

No API key required for basic use. Provides real crypto news sentiment as a
drop-in replacement when X/twikit is unavailable.

API endpoint: https://min-api.cryptocompare.com/data/v2/news/
Docs: https://developers.cryptocompare.com/documentation/legacy/News/Feed
"""
from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.models.schemas import XSignal
from app.signals.sentiment import classify_text
from app.signals.x_provider_base import XProviderBase
from app.signals.x_score import calculate_x_score

logger = logging.getLogger(__name__)

_BASE_URL = "https://min-api.cryptocompare.com/data/v2/news/"

# Map trading pairs → CryptoCompare category tags
_PAIR_CATEGORIES: dict[str, list[str]] = {
    "BTC/USD":  ["BTC", "Bitcoin"],
    "ETH/USD":  ["ETH", "Ethereum"],
    "SOL/USD":  ["SOL", "Solana"],
    "XRP/USD":  ["XRP", "Ripple"],
    "DOGE/USD": ["DOGE", "Dogecoin"],
}
_FALLBACK_CATEGORY = "Cryptocurrency"

# Cache to avoid hammering the API on every poll cycle
_CACHE_TTL = 300  # seconds — refresh news every 5 minutes
_cache: dict[str, tuple[float, list[XSignal]]] = {}   # pair → (ts, signals)


class CryptoNewsProvider(XProviderBase):
    """Real crypto news sentiment using CryptoCompare's public news API."""

    provider_name = "cryptonews"
    live_feed = True

    def __init__(self, api_key: str = "") -> None:
        self._api_key = api_key  # optional — basic use is key-free

    async def latest(self, pairs: list[str]) -> list[XSignal]:
        results: list[XSignal] = []
        now = time.monotonic()

        for pair in pairs:
            # Return cached result if still fresh
            if pair in _cache:
                ts, cached = _cache[pair]
                if now - ts < _CACHE_TTL:
                    results.extend(cached)
                    continue

            categories = _PAIR_CATEGORIES.get(pair, [_FALLBACK_CATEGORY])
            signal = await self._fetch_signal(pair, categories[0])
            _cache[pair] = (now, [signal])
            results.append(signal)

        return results

    async def _fetch_signal(self, pair: str, category: str) -> XSignal:
        params: dict[str, Any] = {
            "lang": "EN",
            "categories": category,
            "sortOrder": "latest",
            "limit": 20,
        }
        if self._api_key:
            params["api_key"] = self._api_key

        posts = []
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(_BASE_URL, params=params)
                resp.raise_for_status()
                data = resp.json()

            articles = data.get("Data", [])
            for article in articles[:15]:
                title = article.get("title", "")
                body  = article.get("body", "")
                text  = f"{title}. {body[:200]}" if body else title
                if not text.strip():
                    continue
                sentiment = classify_text(text)
                if sentiment.get("spam"):
                    continue
                # Use title word count as a rough credibility proxy
                credibility = min(90, 50 + len(title.split()) * 2)
                posts.append({
                    "text": text,
                    "credibility": credibility,
                    "engagement": 50,  # neutral — no engagement data from this API
                })

            logger.info(
                "CryptoNews: fetched %d articles for %s → %d usable posts",
                len(articles), pair, len(posts),
            )
        except Exception as exc:
            logger.warning("CryptoNews: fetch failed for %s — %s", pair, exc)

        if not posts:
            posts = [{"text": "neutral crypto market conditions", "credibility": 50, "engagement": 30}]

        scored = calculate_x_score(posts)
        return XSignal(
            pair=pair,
            score=scored["score"],
            state=scored["state"],
            risk_alert=scored["risk_alert"],
            reason=scored["reason"],
            provider=self.provider_name,
            provider_mock=False,
        )
