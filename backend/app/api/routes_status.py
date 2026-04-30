from fastapi import APIRouter
from app.config import get_settings
from app import runtime
from app.signals.x_twikit_provider import get_x_status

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
