"""
CoinAPI institutional-grade data client.

CoinAPI exposes tick-level feeds, L2/L3 order-book snapshots, and historical OHLCV
data normalised across 300+ exchanges. Their hosted MCP server provides the same
data to Claude agents natively (53 self-describing tools). This REST client is used
by the engine loop when MARKET_DATA_SOURCE=coinapi so the bot can pull exact, raw
datasets without middleware noise.

Requirements: set COINAPI_KEY in your .env file.
Docs: https://docs.coinapi.io/
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

_BASE = "https://rest.coinapi.io/v1"


class CoinAPIError(RuntimeError):
    pass


class CoinAPIClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = httpx.AsyncClient(
            timeout=15,
            headers={"X-CoinAPI-Key": settings.coinapi_key},
        )

    async def close(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _get(self, path: str, params: dict | None = None) -> dict | list:
        if not self.settings.coinapi_key:
            raise CoinAPIError("COINAPI_KEY is not configured.")
        response = await self._client.get(f"{_BASE}{path}", params=params or {})
        if response.status_code == 429:
            raise CoinAPIError("CoinAPI rate limit reached. Consider upgrading your plan.")
        if response.status_code == 401:
            raise CoinAPIError("Invalid COINAPI_KEY.")
        response.raise_for_status()
        return response.json()

    def _coinapi_symbol(self, pair: str, exchange: str | None = None) -> str:
        """
        Convert friendly pair (BTC/USD) to CoinAPI symbol ID.
        Example: BTC/USD on Kraken → KRAKEN_SPOT_BTC_USD
        """
        exch = (exchange or self.settings.coinapi_exchange_id).upper()
        base, quote = pair.upper().replace("-", "/").split("/")
        return f"{exch}_SPOT_{base}_{quote}"

    # ------------------------------------------------------------------
    # Current quote (bid/ask)
    # ------------------------------------------------------------------

    async def get_ticker(self, pair: str, exchange: str | None = None) -> dict:
        symbol = self._coinapi_symbol(pair, exchange)
        try:
            data = await self._get(f"/quotes/{symbol}/current")
        except Exception as exc:
            raise CoinAPIError(f"get_ticker({pair}): {exc}") from exc
        bid = float(data.get("bid_price") or 0)
        ask = float(data.get("ask_price") or 0)
        mid = (bid + ask) / 2 if (bid and ask) else 0.0
        spread_pct = ((ask - bid) / mid * 100) if mid else 0.0
        return {
            "pair": pair,
            "bid": bid,
            "ask": ask,
            "last": mid,
            "spread_pct": spread_pct,
            "volume_24h": 0.0,  # quotes endpoint doesn't include volume
            "symbol_id": symbol,
            "source": "coinapi",
        }

    # ------------------------------------------------------------------
    # L2 order-book snapshot
    # ------------------------------------------------------------------

    async def get_order_book(self, pair: str, limit: int = 25, exchange: str | None = None) -> dict:
        symbol = self._coinapi_symbol(pair, exchange)
        try:
            data = await self._get(f"/orderbooks/{symbol}/current", params={"limit_levels": limit})
        except Exception as exc:
            raise CoinAPIError(f"get_order_book({pair}): {exc}") from exc
        bids = [[float(lvl["price"]), float(lvl["size"])] for lvl in (data.get("bids") or [])]
        asks = [[float(lvl["price"]), float(lvl["size"])] for lvl in (data.get("asks") or [])]
        return {
            "symbol_id": symbol,
            "bids": bids,
            "asks": asks,
            "source": "coinapi",
        }

    # ------------------------------------------------------------------
    # OHLCV history
    # ------------------------------------------------------------------

    async def get_ohlcv(
        self,
        pair: str,
        period: str = "1MIN",
        limit: int = 200,
        exchange: str | None = None,
    ) -> list[dict]:
        """
        period examples: 1SEC, 1MIN, 5MIN, 15MIN, 1HRS, 1DAY
        Returns list of {time, open, high, low, close, volume} dicts.
        """
        symbol = self._coinapi_symbol(pair, exchange)
        params: dict = {"period_id": period, "limit": limit}
        try:
            data = await self._get(f"/ohlcv/{symbol}/history", params=params)
        except Exception as exc:
            raise CoinAPIError(f"get_ohlcv({pair}): {exc}") from exc
        return [
            {
                "time": candle.get("time_period_start"),
                "open": float(candle.get("price_open") or 0),
                "high": float(candle.get("price_high") or 0),
                "low": float(candle.get("price_low") or 0),
                "close": float(candle.get("price_close") or 0),
                "volume": float(candle.get("volume_traded") or 0),
            }
            for candle in (data if isinstance(data, list) else [])
        ]

    # ------------------------------------------------------------------
    # Tick-level trade history
    # ------------------------------------------------------------------

    async def get_trades(
        self,
        pair: str,
        limit: int = 100,
        exchange: str | None = None,
    ) -> list[dict]:
        symbol = self._coinapi_symbol(pair, exchange)
        params: dict = {"limit": limit}
        try:
            data = await self._get(f"/trades/{symbol}/history", params=params)
        except Exception as exc:
            raise CoinAPIError(f"get_trades({pair}): {exc}") from exc
        return [
            {
                "time": t.get("time_exchange"),
                "side": t.get("taker_side", "unknown"),
                "price": float(t.get("price") or 0),
                "amount": float(t.get("size") or 0),
            }
            for t in (data if isinstance(data, list) else [])
        ]

    # ------------------------------------------------------------------
    # Exchange metadata
    # ------------------------------------------------------------------

    async def list_symbols(self, exchange: str | None = None, filter_asset: str | None = None) -> list[dict]:
        exch = (exchange or self.settings.coinapi_exchange_id).upper()
        params: dict = {"filter_exchange_id": exch}
        if filter_asset:
            params["filter_asset_id"] = filter_asset.upper()
        try:
            data = await self._get("/symbols", params=params)
        except Exception as exc:
            raise CoinAPIError(f"list_symbols: {exc}") from exc
        return data if isinstance(data, list) else []

    @property
    def available(self) -> bool:
        return bool(self.settings.coinapi_key)

    def status(self) -> dict:
        return {
            "available": self.available,
            "exchange_id": self.settings.coinapi_exchange_id,
        }
