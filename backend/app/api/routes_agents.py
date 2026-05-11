"""
API routes for the two-agent Claude research + trading system.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import agents as _agents_pkg
from app.agents import orchestrator
from app.config import get_settings

router = APIRouter(prefix="/api/agents", tags=["agents"])


class StartRequest(BaseModel):
    research_interval_seconds: int = Field(default=300, ge=30, le=3600)
    paper_mode: bool = Field(default=True)


@router.post("/start")
async def start_agents(req: StartRequest):
    """Start the Research + Trading agent pipeline."""
    from app import runtime  # import here to avoid circular imports

    settings = get_settings()
    api_key = getattr(settings, "anthropic_api_key", "") or ""

    if not api_key:
        import os
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    if not api_key:
        raise HTTPException(400, "ANTHROPIC_API_KEY not set — add it to your .env file")

    broker = runtime.paper_broker if req.paper_mode else runtime.live_broker
    if broker is None:
        raise HTTPException(503, "Broker not initialized — wait for the engine to start")

    result = orchestrator.start(
        api_key=api_key,
        broker=broker,
        market_client=getattr(runtime, "kraken_client", None),
        ccxt_client=getattr(runtime, "ccxt_client", None),
        coinapi_client=getattr(runtime, "coinapi_client", None),
        paper_mode=req.paper_mode,
        research_interval_seconds=req.research_interval_seconds,
    )

    if not result.get("ok"):
        raise HTTPException(409, result.get("error", "Failed to start"))
    return result


@router.post("/stop")
def stop_agents():
    """Stop the agent pipeline."""
    result = orchestrator.stop()
    if not result.get("ok"):
        raise HTTPException(409, result.get("error", "Failed to stop"))
    return result


@router.post("/pause")
def pause_agents():
    result = orchestrator.pause()
    if not result.get("ok"):
        raise HTTPException(409, result.get("error"))
    return result


@router.post("/resume")
def resume_agents():
    result = orchestrator.resume()
    if not result.get("ok"):
        raise HTTPException(409, result.get("error"))
    return result


@router.get("/status")
def agent_status():
    """Get current orchestrator state, last recommendation, and last execution."""
    return orchestrator.get_status()


@router.get("/history")
def execution_history():
    """Get the last 100 trade execution results from the Trading Agent."""
    return {
        "count": len(orchestrator.get_execution_history()),
        "executions": orchestrator.get_execution_history(),
    }
