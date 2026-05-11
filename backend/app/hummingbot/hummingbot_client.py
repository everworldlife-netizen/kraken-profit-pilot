"""
Hummingbot Gateway client.

Hummingbot is an open-source Python framework for HFT and market-making. Their
Gateway REST API lets external services (and their MCP server) deploy bots, query
positions, and trigger arbitrage detection. This client wraps that API so the
engine loop can hand off market-making orders to a running Gateway instance.

Configuration:
  HUMMINGBOT_HOST         Gateway host (default: localhost)
  HUMMINGBOT_PORT         Gateway port (default: 15888)
  HUMMINGBOT_PASSWORD     Gateway passphrase
  HUMMINGBOT_ENABLED      Whether to enable the integration (default: false)

MCP: Hummingbot ships an MCP server at https://github.com/hummingbot/hummingbot.
When Claude Code is configured with it, Claude can invoke all Gateway tools natively
from the CLI — this client provides the same capability for the engine loop.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class HummingbotError(RuntimeError):
    pass


class HummingbotClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        base = f"http://{settings.hummingbot_host}:{settings.hummingbot_port}"
        self._client = httpx.AsyncClient(
            base_url=base,
            timeout=10,
            headers={"Content-Type": "application/json"},
        )
        self._authed = False

    async def close(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    async def _ensure_authed(self) -> None:
        if self._authed:
            return
        if not self.settings.hummingbot_password:
            raise HummingbotError("HUMMINGBOT_PASSWORD is not set.")
        try:
            resp = await self._client.post(
                "/gateway/connect",
                json={"passphrase": self.settings.hummingbot_password},
            )
            resp.raise_for_status()
            self._authed = True
        except httpx.ConnectError as exc:
            raise HummingbotError(
                f"Cannot reach Hummingbot Gateway at {self.settings.hummingbot_host}:{self.settings.hummingbot_port}: {exc}"
            ) from exc

    async def _get(self, path: str, params: dict | None = None) -> Any:
        await self._ensure_authed()
        resp = await self._client.get(path, params=params or {})
        resp.raise_for_status()
        return resp.json()

    async def _post(self, path: str, payload: dict | None = None) -> Any:
        await self._ensure_authed()
        resp = await self._client.post(path, json=payload or {})
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Gateway status & info
    # ------------------------------------------------------------------

    async def gateway_status(self) -> dict:
        try:
            return await self._get("/")
        except Exception as exc:
            raise HummingbotError(f"gateway_status: {exc}") from exc

    async def list_connectors(self) -> list[str]:
        try:
            data = await self._get("/connectors")
            return data.get("connectors", [])
        except Exception as exc:
            raise HummingbotError(f"list_connectors: {exc}") from exc

    # ------------------------------------------------------------------
    # AMM / DEX liquidity
    # ------------------------------------------------------------------

    async def get_price(self, chain: str, network: str, connector: str, base: str, quote: str, amount: float, side: str = "BUY") -> dict:
        """Fetch AMM price quote from Gateway DEX connector."""
        try:
            return await self._get(
                "/amm/price",
                params={"chain": chain, "network": network, "connector": connector, "base": base, "quote": quote, "amount": amount, "side": side},
            )
        except Exception as exc:
            raise HummingbotError(f"get_price: {exc}") from exc

    async def execute_swap(self, chain: str, network: str, connector: str, base: str, quote: str, amount: float, side: str, slippage: float = 1.0) -> dict:
        """Submit a DEX swap via Gateway."""
        try:
            return await self._post(
                "/amm/trade",
                {"chain": chain, "network": network, "connector": connector, "base": base, "quote": quote, "amount": amount, "side": side, "allowedSlippage": f"{slippage}%"},
            )
        except Exception as exc:
            raise HummingbotError(f"execute_swap: {exc}") from exc

    # ------------------------------------------------------------------
    # CEX order management (delegated to Hummingbot strategies)
    # ------------------------------------------------------------------

    async def list_bots(self) -> list[dict]:
        """List running Hummingbot strategy instances."""
        try:
            data = await self._get("/status")
            return data.get("strategies", [])
        except Exception as exc:
            raise HummingbotError(f"list_bots: {exc}") from exc

    async def start_strategy(self, config_file: str) -> dict:
        """Start a Hummingbot strategy from a YAML config file path."""
        try:
            return await self._post("/start", {"config_file_name": config_file})
        except Exception as exc:
            raise HummingbotError(f"start_strategy: {exc}") from exc

    async def stop_strategy(self) -> dict:
        try:
            return await self._post("/stop", {"skip_order_cancellation": False})
        except Exception as exc:
            raise HummingbotError(f"stop_strategy: {exc}") from exc

    # ------------------------------------------------------------------
    # Wallet / balances
    # ------------------------------------------------------------------

    async def get_balances(self, chain: str, network: str, address: str) -> dict:
        try:
            return await self._get(
                "/wallet/balances",
                params={"chain": chain, "network": network, "address": address},
            )
        except Exception as exc:
            raise HummingbotError(f"get_balances: {exc}") from exc

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @property
    def enabled(self) -> bool:
        return self.settings.hummingbot_enabled

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "host": self.settings.hummingbot_host,
            "port": self.settings.hummingbot_port,
            "authed": self._authed,
        }
