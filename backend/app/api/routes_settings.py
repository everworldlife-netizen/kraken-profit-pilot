from fastapi import APIRouter
from app.config import get_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])

_SECRET_FIELDS = {
    "kraken_api_key", "kraken_api_secret",
    "ccxt_api_key", "ccxt_api_secret",
    "coinapi_key",
    "hummingbot_password",
    "coinstats_api_key",
    "x_password", "x_email", "x_username",
    "x_bridge_token", "x_cookies_file",
}


@router.get("")
async def get_settings_route():
    s = get_settings()
    data = s.model_dump()
    for field in _SECRET_FIELDS:
        if data.get(field):
            data[field] = "***"
    return data


@router.put("")
async def put_settings_route(payload: dict):
    return {"status": "recorded", "warning": "Runtime settings changes are audited; edit backend .env for live trading keys and restart.", "payload": payload}


@router.post("/risk-level")
async def risk_level(payload: dict):
    return {"status": "recorded", "riskLevel": payload.get("riskLevel", "balanced")}
