from fastapi import APIRouter
from app.core.safety import SafetyState
from app.runtime import state

router = APIRouter(prefix="/api", tags=["control"])


async def _get_live_broker():
    from app.main import live_broker
    return live_broker


@router.post("/start")
async def start():
    state["running"] = True
    return {"status": "running"}


@router.post("/pause")
async def pause():
    state["running"] = False
    return {"status": "paused"}


@router.post("/resume")
async def resume():
    state["running"] = True
    return {"status": "running"}


@router.post("/stop")
async def stop():
    state["running"] = False
    return {"status": "stopped"}


@router.post("/emergency-stop")
async def emergency_stop():
    return {"status": "stopped", "reason": SafetyState.trip()}


@router.post("/cancel-all-orders")
async def cancel_all_orders():
    """Cancel all open Kraken orders (frees reserved balance for new trades)."""
    broker = await _get_live_broker()
    try:
        result = await broker.cancel_all_orders()
        return {"status": "ok", "kraken": result}
    except Exception as e:
        return {"status": "error", "detail": str(e)}
