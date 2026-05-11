"""
Rule-based Research Agent — scans market data and produces TradingRecommendation
objects using momentum, volume, and spread analysis. No LLM API required.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class TradingRecommendation:
    pair: str
    action: str  # buy | sell | hold
    confidence: float
    entry_price: float | None
    stop_loss_pct: float
    take_profit_pct: float
    position_size_pct: float
    timeframe: str
    reasoning: str
    signals: dict
    timestamp: float = field(default_factory=time.time)

    def is_actionable(self) -> bool:
        return self.action in ("buy", "sell") and self.confidence >= 0.65

    def to_dict(self) -> dict:
        return {
            "pair": self.pair,
            "action": self.action,
            "confidence": self.confidence,
            "entry_price": self.entry_price,
            "stop_loss_pct": self.stop_loss_pct,
            "take_profit_pct": self.take_profit_pct,
            "position_size_pct": self.position_size_pct,
            "timeframe": self.timeframe,
            "reasoning": self.reasoning,
            "signals": self.signals,
            "timestamp": self.timestamp,
        }


def _ema(values: list[float], period: int) -> float:
    if not values:
        return 0.0
    k = 2 / (period + 1)
    ema = values[0]
    for v in values[1:]:
        ema = v * k + ema * (1 - k)
    return ema


def _rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def _volume_usd(ticker: dict) -> float:
    """Return best available estimate of 24h USD volume from a ticker dict."""
    last = float(ticker.get("last", ticker.get("close", 0)) or 0)
    # CCXT / CoinAPI use quote_volume
    qv = ticker.get("quote_volume") or ticker.get("quoteVolume")
    if qv:
        return float(qv)
    # KrakenRestClient uses volume_24h in base currency
    bv = ticker.get("volume_24h") or ticker.get("volume") or ticker.get("baseVolume")
    if bv and last > 0:
        return float(bv) * last
    return 0.0


def _score_pair(ticker: dict, candles: list) -> tuple[float, str, dict]:
    """
    Score a pair using momentum + volume signals.
    Returns (confidence, action, signals_dict).
    """
    try:
        change_24h = float(ticker.get("percentage", ticker.get("change_pct", 0)) or 0)
        volume_24h = _volume_usd(ticker)
        last = float(ticker.get("last", ticker.get("close", 0)) or 0)
        bid = float(ticker.get("bid", last) or last)
        ask = float(ticker.get("ask", last) or last)
        spread_pct = ((ask - bid) / bid * 100) if bid > 0 else 99.0
    except (TypeError, ZeroDivisionError):
        return 0.0, "hold", {}

    closes = []
    volumes = []
    if candles:
        for c in candles:
            if isinstance(c, (list, tuple)) and len(c) >= 5:
                closes.append(float(c[4]))
                if len(c) >= 6:
                    volumes.append(float(c[5]))
            elif isinstance(c, dict):
                closes.append(float(c.get("close", 0)))
                volumes.append(float(c.get("volume", 0)))

    rsi = _rsi(closes) if len(closes) >= 15 else 50.0
    ema_fast = _ema(closes[-12:], 8) if len(closes) >= 8 else last
    ema_slow = _ema(closes[-26:], 21) if len(closes) >= 21 else last
    ema_cross = (ema_fast - ema_slow) / ema_slow * 100 if ema_slow else 0.0

    vol_trend = 0.0
    if len(volumes) >= 10:
        recent_vol = sum(volumes[-3:]) / 3
        baseline_vol = sum(volumes[-10:-3]) / 7
        vol_trend = (recent_vol - baseline_vol) / baseline_vol * 100 if baseline_vol else 0.0

    signals = {
        "rsi": round(rsi, 1),
        "ema_cross_pct": round(ema_cross, 3),
        "change_24h_pct": round(change_24h, 2),
        "volume_24h_usd": round(volume_24h, 0),
        "spread_pct": round(spread_pct, 4),
        "volume_trend_pct": round(vol_trend, 1),
    }

    # Reject illiquid pairs
    if spread_pct > 0.8 or volume_24h < 50_000:
        return 0.0, "hold", signals

    score = 0.0
    action = "hold"

    # Momentum signals
    if change_24h > 2.0:
        score += 0.2
    if change_24h > 5.0:
        score += 0.1

    # EMA cross
    if ema_cross > 0.1:
        score += 0.25
        action = "buy"
    elif ema_cross < -0.1:
        score -= 0.25
        action = "sell"

    # RSI
    if 40 <= rsi <= 65 and action == "buy":
        score += 0.2
    elif rsi > 75:
        score -= 0.15  # overbought
    elif rsi < 30 and action == "hold":
        score += 0.15
        action = "buy"

    # Volume confirmation
    if vol_trend > 20:
        score += 0.15
    elif vol_trend < -20:
        score -= 0.1

    confidence = min(max(abs(score), 0.0), 1.0)
    if score < 0:
        action = "sell"
    elif score < 0.3:
        action = "hold"

    return confidence, action, signals


class ResearchAgent:
    """
    Rule-based market scanner. No LLM API needed.
    Scans top pairs, scores them on momentum/volume/RSI/EMA,
    and emits the best TradingRecommendation each cycle.
    """

    def __init__(
        self,
        api_key: str = "",  # unused, kept for interface compatibility
        market_client: Any = None,
        ccxt_client: Any = None,
        coinapi_client: Any = None,
    ):
        self._market_client = market_client
        self._ccxt_client = ccxt_client
        self._coinapi_client = coinapi_client
        self._cycle = 0

    # Verified Kraken USD pairs (batch-compatible — no unknown asset errors)
    _SCAN_PAIRS = [
        "BTC/USD", "ETH/USD", "SOL/USD", "ADA/USD", "DOT/USD",
        "AVAX/USD", "LINK/USD", "ATOM/USD", "UNI/USD", "ALGO/USD",
        "NEAR/USD", "FIL/USD", "TRX/USD", "APT/USD",
    ]

    async def _get_tickers(self) -> dict:
        try:
            # Only use CCXT if it's available AND has markets loaded (non-empty exchange)
            ccxt_ready = (
                self._ccxt_client
                and getattr(self._ccxt_client, "available", False)
                and getattr(getattr(self._ccxt_client, "_exchange", None), "markets", None)
            )
            if ccxt_ready:
                return await self._ccxt_client.get_tickers([])
            if self._market_client:
                # Fetch in chunks of 8 to avoid Kraken batch errors on unknown pairs
                results: dict = {}
                chunk_size = 8
                for i in range(0, len(self._SCAN_PAIRS), chunk_size):
                    chunk = self._SCAN_PAIRS[i:i + chunk_size]
                    try:
                        batch = await self._market_client.get_tickers(chunk)
                        results.update(batch)
                    except Exception as e:
                        log.debug("Ticker chunk failed (%s), trying individually: %s", chunk, e)
                        for pair in chunk:
                            try:
                                single = await self._market_client.get_tickers([pair])
                                results.update(single)
                            except Exception:
                                pass
                return results
        except Exception as e:
            log.warning("get_tickers failed: %s", e)
        return {}

    async def _get_ohlcv(self, pair: str) -> list:
        try:
            if self._ccxt_client and getattr(self._ccxt_client, "available", False):
                return await self._ccxt_client.get_ohlcv(pair, timeframe="1h", limit=50)
            if self._market_client:
                return await self._market_client.get_ohlcv(pair, interval=60, limit=50)
        except Exception as e:
            log.debug("get_ohlcv %s failed: %s", pair, e)
        return []

    async def analyze(self) -> TradingRecommendation | None:
        self._cycle += 1
        log.info("Research Agent: scanning markets (cycle %d)", self._cycle)

        tickers = await self._get_tickers()
        if not tickers:
            log.warning("Research Agent: no ticker data available")
            return None

        # Filter to USD pairs with meaningful volume
        usd_pairs = {
            p: t for p, t in tickers.items()
            if p.endswith("/USD") and _volume_usd(t) > 50_000
        }

        # Sort by 24h USD volume descending, take top 20
        top_pairs = sorted(
            usd_pairs.items(),
            key=lambda x: _volume_usd(x[1]),
            reverse=True,
        )[:20]

        if not top_pairs:
            log.warning("Research Agent: no qualifying pairs found")
            return None

        # Score each pair (fetch OHLCV for top 8 by volume)
        scored: list[tuple[float, str, str, dict, dict]] = []
        tasks = [(pair, ticker) for pair, ticker in top_pairs[:8]]

        for pair, ticker in tasks:
            candles = await self._get_ohlcv(pair)
            confidence, action, signals = _score_pair(ticker, candles)
            last_price = float(ticker.get("last", ticker.get("close", 0)) or 0)
            scored.append((confidence, action, pair, signals, {"last": last_price}))

        # Pick highest-confidence actionable recommendation
        scored.sort(key=lambda x: x[0], reverse=True)
        best = scored[0] if scored else None

        if not best or best[0] < 0.3:
            return TradingRecommendation(
                pair=top_pairs[0][0],
                action="hold",
                confidence=0.0,
                entry_price=None,
                stop_loss_pct=-1.5,
                take_profit_pct=2.0,
                position_size_pct=0.0,
                timeframe="swing",
                reasoning="No high-confidence opportunity found this cycle.",
                signals={},
            )

        confidence, action, pair, signals, meta = best
        entry = meta["last"]

        reasoning_parts = [
            f"RSI={signals.get('rsi', '?')}",
            f"EMA cross={signals.get('ema_cross_pct', '?')}%",
            f"24h change={signals.get('change_24h_pct', '?')}%",
            f"vol trend={signals.get('volume_trend_pct', '?')}%",
            f"spread={signals.get('spread_pct', '?')}%",
        ]

        rec = TradingRecommendation(
            pair=pair,
            action=action if confidence >= 0.65 else "hold",
            confidence=confidence,
            entry_price=entry if entry > 0 else None,
            stop_loss_pct=-1.5,
            take_profit_pct=2.5,
            position_size_pct=min(confidence * 15, 10.0),
            timeframe="swing",
            reasoning=f"{action.upper()} signal on {pair}: " + ", ".join(reasoning_parts),
            signals=signals,
        )

        log.info(
            "Research Agent: cycle %d → %s %s (confidence=%.2f)",
            self._cycle, rec.action, rec.pair, rec.confidence,
        )
        return rec
