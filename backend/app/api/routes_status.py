from fastapi import APIRouter
from app.config import get_settings
from app import runtime
from app.signals.x_twikit_provider import get_x_status
from app.exchange.kraken_rest import KrakenApiError

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/status")
async def status():
    settings = get_settings()
    provider = runtime.x_provider
    provider_name = getattr(provider, "provider_name", settings.x_provider)
    provider_live = bool(getattr(provider, "live_feed", False))
    payload = {
        "app": settings.app_name,
        "mode": "live" if settings.live_enabled else "paper",
        "running": runtime.state["running"],
        "liveTrading": settings.live_trading,
        "signal_provider": provider_name,
        "signal_provider_live": provider_live,
    }
    if provider_name == "twikit":
        payload.update(get_x_status())
    return payload


@router.get("/snapshot")
async def snapshot():
    return runtime.state["snapshot"] or {"botStatus": "starting", "mode": "paper", "opportunities": [], "signals": []}


@router.get("/kraken/debug")
async def kraken_debug():
    """Diagnostic: show Kraken balance, open orders, and order attempts from the live broker."""
    from app.main import live_broker, kraken_client
    out: dict = {}
    try:
        out["balance"] = await kraken_client.get_balance()
    except Exception as e:
        out["balance_error"] = str(e)
    try:
        out["open_orders"] = await kraken_client.get_open_orders()
    except Exception as e:
        out["open_orders_error"] = str(e)
    try:
        out["pair_minimums"] = await live_broker._get_pair_minimums()
        out["pair_costmins"] = getattr(kraken_client, "_pair_costmins", {})
    except Exception as e:
        out["minimums_error"] = str(e)
    out["order_attempts"] = live_broker.order_attempts[-10:]
    return out
