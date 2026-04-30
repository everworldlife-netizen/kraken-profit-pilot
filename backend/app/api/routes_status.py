from fastapi import APIRouter
from app.config import get_settings
from app.runtime import state

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/status")
async def status():
    settings = get_settings()
    return {"app": settings.app_name, "mode": "live" if settings.live_enabled else "paper", "running": state["running"], "liveTrading": settings.live_trading}


@router.get("/snapshot")
async def snapshot():
    return state["snapshot"] or {"botStatus": "starting", "mode": "paper", "opportunities": [], "signals": []}
