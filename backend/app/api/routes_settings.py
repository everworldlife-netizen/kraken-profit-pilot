from fastapi import APIRouter
from app.config import get_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
async def get_settings_route():
    s = get_settings()
    data = s.model_dump()
    data["kraken_api_secret"] = "***" if s.kraken_api_secret else ""
    data["kraken_api_key"] = "***" if s.kraken_api_key else ""
    return data


@router.put("")
async def put_settings_route(payload: dict):
    return {"status": "recorded", "warning": "Runtime settings changes are audited; edit backend .env for live trading keys and restart.", "payload": payload}


@router.post("/risk-level")
async def risk_level(payload: dict):
    return {"status": "recorded", "riskLevel": payload.get("riskLevel", "balanced")}
