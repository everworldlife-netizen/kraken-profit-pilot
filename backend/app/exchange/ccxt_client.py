"""
CCXT-based universal exchange client.

Provides the same interface as KrakenRestClient for public market data (tickers,
OHLCV, order books) but works across 100+ exchanges via the CCXT library.
Private order-execution endpoints remain in KrakenRestClient to preserve the
existing HMAC auth and Kraken-specific order semantics.

Set CCXT_EXCHANGE=kraken (default) or any CCXT exchange ID to switch data source.
"""

from __future__ import annotations

import logging
from typing import Any

try:
    import ccxt.async_support as ccxt
    CCXT_AVAILABLE = True
except ImportError:
    CCXT_AVAILABLE = False

from app.config import Settings

logger = logging.getLogger(__name__)


class CCXTClientError(RuntimeError):
    pass


class CCXTClient:
    """Thin async wrapper around a CCXT exchange instance."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._exchange: Any = None
        self._exchange_id = settings.ccxt_exchange.lower()
        self._initialized = False

    def _build_exchange(self) -> Any:
        if not CCXT_AVAILABLE:
            raise CCXTClientError(
                "ccxt is not installed. Run: pip install ccxt"
            )
        exchange_class = getattr(ccxt, self._exchange_id, None)
        if exchange_class is None:
            raise CCXTClientError(f"Unknown CCXT exchange: {self._exchange_id!r}")
        config: dict[str, Any] = {
            "enableRateLimit": True,
            "timeout": 15000,
        }
        # Thread API keys through if targeting the same exchange as Kraken
        if self._exchange_id == "kraken" and self.settings.kraken_api_key:
            config["apiKey"] = self.settings.kraken_api_key
            config["secret"] = self.settings.kraken_api_secret
        # Generic key support for other exchanges
        if self.settings.ccxt_api_key:
            config["apiKey"] = self.settings.ccxt_api_key
        if self.settings.ccxt_api_secret:
            config["secret"] = self.settings.ccxt_api_secret
        return exchange_class(config)

    async def _ensure_initialized(self) -> None:
        if not self._initialized:
            if self._exchange is None:
                self._exchange = self._build_exchange()
            if self.settings.ccxt_load_markets:
                try:
                    await self._exchange.load_markets()
                except Exception as exc:
                    logger.warning("CCXT load_markets failed: %s", exc)
            self._initialized = True

    async def close(self) -> None:
        if self._exchange is not None:
            try:
                await self._exchange.close()
            except Exception:
                pass
            self._exchange = None
            self._initialized = False

    # ------------------------------------------------------------------
    # Public market data – same return shape as KrakenRestClient
    # ------------------------------------------------------------------

    async def get_ticker(self, pair: str) -> dict:
        await self._ensure_initialized()
        try:
            raw = await self._exchange.fetch_ticker(pair)
        except Exception as exc:
            raise CCXTClientError(f"get_ticker({pair}): {exc}") from exc
        bid = float(raw.get("bid") or 0)
        ask = float(raw.get("ask") or 0)
        last = float(raw.get("last") or 0)
        spread_pct = ((ask - bid) / last * 100) if last else 0.0
        volume_24h = float(raw.get("baseVolume") or 0)
        return {
            "pair": pair,
            "bid": bid,
            "ask": ask,
            "last": last,
            "spread_pct": spread_pct,
            "volume_24h": volume_24h,
            "source": f"ccxt:{self._exchange_id}",
        }

    async def get_tickers(self, pairs: list[str]) -> dict[str, dict]:
        await self._ensure_initialized()
        result: dict[str, dict] = {}
        # Some exchanges support fetch_tickers() in bulk; fall back to serial calls.
        if self._exchange.has.get("fetchTickers"):
            try:
                raw_map = await self._exchange.fetch_tickers(pairs)
                for pair in pairs:
                    raw = raw_map.get(pair)
                    if raw is None:
                        continue
                    bid = float(raw.get("bid") or 0)
                    ask = float(raw.get("ask") or 0)
                    last = float(raw.get("last") or 0)
                    spread_pct = ((ask - bid) / last * 100) if last else 0.0
                    result[pair] = {
                        "pair": pair,
                        "bid": bid,
                        "ask": ask,
                        "last": last,
                        "spread_pct": spread_pct,
                        "volume_24h": float(raw.get("baseVolume") or 0),
                        "source": f"ccxt:{self._exchange_id}",
                    }
                return result
            except Exception as exc:
                logger.warning("fetch_tickers bulk failed, falling back to serial: %s", exc)
        for pair in pairs:
            try:
                result[pair] = await self.get_ticker(pair)
            except Exception as exc:
                logger.warning("CCXT get_ticker(%s) skipped: %s", pair, exc)
        return result

    async def get_ohlcv(self, pair: str, timeframe: str = "1m", limit: int = 200) -> list[list]:
        """Return list of [timestamp_ms, open, high, low, close, volume]."""
        await self._ensure_initialized()
        try:
            return await self._exchange.fetch_ohlcv(pair, timeframe=timeframe, limit=limit)
        except Exception as exc:
            raise CCXTClientError(f"get_ohlcv({pair}): {exc}") from exc

    async def get_order_book(self, pair: str, limit: int = 25) -> dict:
        """Return {"bids": [[price, qty], ...], "asks": [[price, qty], ...]}."""
        await self._ensure_initialized()
        try:
            raw = await self._exchange.fetch_order_book(pair, limit=limit)
            return {"bids": raw.get("bids", []), "asks": raw.get("asks", [])}
        except Exception as exc:
            raise CCXTClientError(f"get_order_book({pair}): {exc}") from exc

    async def get_trades(self, pair: str, limit: int = 100) -> list[dict]:
        """Return recent public trades."""
        await self._ensure_initialized()
        try:
            raw = await self._exchange.fetch_trades(pair, limit=limit)
            return [
                {
                    "id": t.get("id"),
                    "timestamp": t.get("timestamp"),
                    "side": t.get("side"),
                    "price": float(t.get("price") or 0),
                    "amount": float(t.get("amount") or 0),
                }
                for t in raw
            ]
        except Exception as exc:
            raise CCXTClientError(f"get_trades({pair}): {exc}") from exc

    async def list_pairs(self) -> list[str]:
        """Return all trading pairs available on the exchange."""
        await self._ensure_initialized()
        markets = self._exchange.markets or {}
        return sorted(markets.keys())

    async def list_usd_pairs(self) -> list[str]:
        """Return USD/USDT/USDC quote pairs available on the exchange."""
        await self._ensure_initialized()
        stables = {"USD", "USDT", "USDC", "BUSD"}
        markets = self._exchange.markets or {}
        pairs = [
            symbol
            for symbol, meta in markets.items()
            if meta.get("quote", "").upper() in stables and meta.get("active", True)
        ]
        return sorted(pairs)

    # ------------------------------------------------------------------
    # Exchange metadata
    # ------------------------------------------------------------------

    @property
    def exchange_id(self) -> str:
        return self._exchange_id

    @property
    def available(self) -> bool:
        return CCXT_AVAILABLE

    def status(self) -> dict:
        return {
            "available": CCXT_AVAILABLE,
            "exchange": self._exchange_id,
            "initialized": self._initialized,
        }
