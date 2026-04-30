from fastapi import APIRouter
from app import runtime

router = APIRouter(prefix="/api/learning", tags=["learning"])


@router.get("/strategies")
async def strategies():
    return runtime.learning_engine.snapshot()


@router.get("/promotions")
async def promotions():
    return runtime.learning_engine.snapshot()["strategies"]


@router.post("/approve-promotion")
async def approve(payload: dict):
    return {"status": "manual approval recorded", "note": "Hard safety limits and live trading state are never changed by learning.", "payload": payload}


@router.post("/reject-promotion")
async def reject(payload: dict):
    return {"status": "rejected", "payload": payload}
