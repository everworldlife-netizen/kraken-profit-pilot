"""
API routes for the rule-based research + trading agent pipeline.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents import orchestrator

router = APIRouter(prefix="/api/agents", tags=["agents"])


class StartRequest(BaseModel):
    research_interval_seconds: int = Field(default=300, ge=30, le=3600)
    paper_mode: bool = Field(default=True)


@router.post("/start")
async def start_agents(req: StartRequest):
    """Start the Research + Trading agent pipeline."""
    from app import runtime  # import here to avoid circular imports
    from app.config import get_settings
    from app.exchange.kraken_rest import KrakenRestClient

    settings = get_settings()
    # paper_mode is always derived from server settings, never from the caller,
    # to prevent unauthenticated requests from triggering live trading.
    paper_mode = not settings.live_enabled

    broker = runtime.paper_broker if paper_mode else runtime.live_broker
    if broker is None:
        raise HTTPException(503, "Broker not initialized — wait for the engine to start")

    # Prefer the shared runtime client; fall back to a dedicated instance
    market_client = getattr(runtime, "kraken_client", None)
    if market_client is None:
        market_client = KrakenRestClient(settings)

    result = orchestrator.start(
        broker=broker,
        market_client=market_client,
        ccxt_client=getattr(runtime, "ccxt_client", None),
        coinapi_client=getattr(runtime, "coinapi_client", None),
        paper_mode=paper_mode,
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
