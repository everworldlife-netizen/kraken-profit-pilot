"""
Hummingbot Gateway API routes.

Exposes the HummingbotClient capabilities via REST endpoints so the frontend
and Claude Code (via the Hummingbot MCP server) can inspect running bots,
query DEX prices, and trigger strategy management.
"""

import re

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/api/hummingbot", tags=["hummingbot"])

_ALLOWED_CHAINS = {"ethereum", "polygon", "avalanche", "bsc", "arbitrum", "optimism", "base", "solana"}
_ALLOWED_NETWORKS = {"mainnet", "testnet", "devnet", "goerli", "sepolia", "mumbai", "fuji"}
_ETH_ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_SOL_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_CONFIG_FILE_RE = re.compile(r"^[\w\-]+\.yml$")

# Injected at startup from main.py
_client = None


def set_client(client) -> None:
    global _client
    _client = client


def _require_client():
    if _client is None or not _client.enabled:
        raise HTTPException(503, "Hummingbot integration is disabled (set HUMMINGBOT_ENABLED=true).")
    return _client


def _gateway_error(exc: Exception) -> HTTPException:
    return HTTPException(502, "Gateway request failed")


# ------------------------------------------------------------------
# Status & discovery
# ------------------------------------------------------------------


@router.get("/status")
async def gateway_status():
    client = _require_client()
    try:
        return await client.gateway_status()
    except Exception as exc:
        raise _gateway_error(exc)


@router.get("/connectors")
async def list_connectors():
    client = _require_client()
    try:
        return {"connectors": await client.list_connectors()}
    except Exception as exc:
        raise _gateway_error(exc)


@router.get("/bots")
async def list_bots():
    client = _require_client()
    try:
        return {"bots": await client.list_bots()}
    except Exception as exc:
        raise _gateway_error(exc)


# ------------------------------------------------------------------
# AMM price quote
# ------------------------------------------------------------------


class PriceRequest(BaseModel):
    chain: str = "ethereum"
    network: str = "mainnet"
    connector: str = "uniswap"
    base: str = Field(..., pattern=r"^[A-Z0-9]{1,10}$")
    quote: str = Field(..., pattern=r"^[A-Z0-9]{1,10}$")
    amount: float = Field(..., gt=0, le=1_000_000)
    side: str = Field(default="BUY", pattern=r"^(BUY|SELL)$")

    @field_validator("chain")
    @classmethod
    def validate_chain(cls, v: str) -> str:
        if v.lower() not in _ALLOWED_CHAINS:
            raise ValueError(f"Unsupported chain: {v}")
        return v.lower()

    @field_validator("network")
    @classmethod
    def validate_network(cls, v: str) -> str:
        if v.lower() not in _ALLOWED_NETWORKS:
            raise ValueError(f"Unsupported network: {v}")
        return v.lower()


@router.post("/price")
async def get_amm_price(req: PriceRequest):
    client = _require_client()
    try:
        return await client.get_price(
            chain=req.chain,
            network=req.network,
            connector=req.connector,
            base=req.base,
            quote=req.quote,
            amount=req.amount,
            side=req.side,
        )
    except Exception as exc:
        raise _gateway_error(exc)


# ------------------------------------------------------------------
# Strategy control
# ------------------------------------------------------------------


class StartRequest(BaseModel):
    config_file: str

    @field_validator("config_file")
    @classmethod
    def validate_config_file(cls, v: str) -> str:
        if not _CONFIG_FILE_RE.match(v):
            raise ValueError("config_file must be a simple filename ending in .yml (no paths)")
        return v


@router.post("/start")
async def start_strategy(req: StartRequest):
    client = _require_client()
    try:
        return await client.start_strategy(req.config_file)
    except Exception as exc:
        raise _gateway_error(exc)


@router.post("/stop")
async def stop_strategy():
    client = _require_client()
    try:
        return await client.stop_strategy()
    except Exception as exc:
        raise _gateway_error(exc)


# ------------------------------------------------------------------
# Wallet balances
# ------------------------------------------------------------------


def _validate_address(chain: str, address: str) -> None:
    if chain == "solana":
        if not _SOL_ADDR_RE.match(address):
            raise HTTPException(422, "Invalid Solana address format")
    else:
        if not _ETH_ADDR_RE.match(address):
            raise HTTPException(422, "Invalid EVM address format (expected 0x + 40 hex chars)")


@router.get("/balances")
async def get_balances(
    chain: str = Query(...),
    network: str = Query(...),
    address: str = Query(...),
):
    if chain.lower() not in _ALLOWED_CHAINS:
        raise HTTPException(422, f"Unsupported chain: {chain}")
    if network.lower() not in _ALLOWED_NETWORKS:
        raise HTTPException(422, f"Unsupported network: {network}")
    _validate_address(chain.lower(), address)

    client = _require_client()
    try:
        return await client.get_balances(chain=chain.lower(), network=network.lower(), address=address)
    except Exception as exc:
        raise _gateway_error(exc)
