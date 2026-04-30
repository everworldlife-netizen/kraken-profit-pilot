from fastapi import APIRouter
from app.core.safety import SafetyState
from app.runtime import state

router = APIRouter(prefix="/api", tags=["control"])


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
