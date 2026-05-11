"""
Hummingbot Gateway API routes.

Exposes the HummingbotClient capabilities via REST endpoints so the frontend
and Claude Code (via the Hummingbot MCP server) can inspect running bots,
query DEX prices, and trigger strategy management.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/hummingbot", tags=["hummingbot"])

# Injected at startup from main.py
_client = None


def set_client(client) -> None:
    global _client
    _client = client


def _require_client():
    if _client is None or not _client.enabled:
        raise HTTPException(503, "Hummingbot integration is disabled (set HUMMINGBOT_ENABLED=true).")
    return _client


# ------------------------------------------------------------------
# Status & discovery
# ------------------------------------------------------------------


@router.get("/status")
async def gateway_status():
    client = _require_client()
    try:
        return await client.gateway_status()
    except Exception as exc:
        raise HTTPException(502, str(exc))


@router.get("/connectors")
async def list_connectors():
    client = _require_client()
    try:
        return {"connectors": await client.list_connectors()}
    except Exception as exc:
        raise HTTPException(502, str(exc))


@router.get("/bots")
async def list_bots():
    client = _require_client()
    try:
        return {"bots": await client.list_bots()}
    except Exception as exc:
        raise HTTPException(502, str(exc))


# ------------------------------------------------------------------
# AMM price quote
# ------------------------------------------------------------------


class PriceRequest(BaseModel):
    chain: str = "ethereum"
    network: str = "mainnet"
    connector: str = "uniswap"
    base: str
    quote: str
    amount: float
    side: str = "BUY"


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
        raise HTTPException(502, str(exc))


# ------------------------------------------------------------------
# Strategy control
# ------------------------------------------------------------------


class StartRequest(BaseModel):
    config_file: str


@router.post("/start")
async def start_strategy(req: StartRequest):
    client = _require_client()
    try:
        return await client.start_strategy(req.config_file)
    except Exception as exc:
        raise HTTPException(502, str(exc))


@router.post("/stop")
async def stop_strategy():
    client = _require_client()
    try:
        return await client.stop_strategy()
    except Exception as exc:
        raise HTTPException(502, str(exc))


# ------------------------------------------------------------------
# Wallet balances
# ------------------------------------------------------------------


@router.get("/balances")
async def get_balances(chain: str, network: str, address: str):
    client = _require_client()
    try:
        return await client.get_balances(chain=chain, network=network, address=address)
    except Exception as exc:
        raise HTTPException(502, str(exc))
