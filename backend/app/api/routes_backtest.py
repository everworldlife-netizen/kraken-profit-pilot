"""
Freqtrade backtesting API routes.

Allows triggering a full backtest from the frontend or Claude Code CLI.
Results include profit factor, win rate, max drawdown, and trade count
— the same metrics the LearningEngine uses for strategy promotion.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from app.backtest.freqtrade_bridge import FreqtradeBacktestBridge, freqtrade_available
from app.config import get_settings

router = APIRouter(prefix="/api/backtest", tags=["backtest"])

# In-memory store of recent backtest results (last 20)
_results: list[dict] = []
_running = False


class BacktestRequest(BaseModel):
    pairs: list[str] = Field(default=["BTC/USDT", "ETH/USDT", "SOL/USDT"])
    timeframe: str = Field(default="5m", description="Freqtrade timeframe string (1m, 5m, 15m, 1h, 1d)")
    days: int = Field(default=30, ge=1, le=365, description="Number of historical days to test")
    stake_amount: float = Field(default=10.0, gt=0)
    max_open_trades: int = Field(default=8, ge=1, le=50)
    params: dict = Field(
        default_factory=dict,
        description="Strategy parameter overrides: ema_fast, ema_slow, rsi_threshold, sell_rsi_threshold, stoploss, minimal_roi",
    )


@router.get("/available")
def check_available():
    """Check whether Freqtrade is installed and accessible."""
    return {
        "available": freqtrade_available(),
        "note": "Install Freqtrade: pip install freqtrade" if not freqtrade_available() else "Ready",
    }


@router.post("/run")
async def run_backtest(req: BacktestRequest, background_tasks: BackgroundTasks):
    """
    Launch a Freqtrade backtest. Runs asynchronously; poll /api/backtest/results
    for the outcome. Returns immediately with a job-started acknowledgement.
    """
    global _running
    if _running:
        raise HTTPException(409, "A backtest is already running. Please wait for it to complete.")

    settings = get_settings()
    bridge = FreqtradeBacktestBridge(
        pairs=req.pairs,
        exchange="kraken",
        api_key=settings.kraken_api_key,
        api_secret=settings.kraken_api_secret,
    )

    async def _task():
        global _running
        _running = True
        try:
            result = await bridge.run(
                params=req.params,
                timeframe=req.timeframe,
                days=req.days,
                stake_amount=req.stake_amount,
                max_open_trades=req.max_open_trades,
            )
            entry = {
                "request": req.model_dump(),
                "summary": result.summary(),
                "stdout_tail": result.stdout[-1000:],
            }
            _results.append(entry)
            if len(_results) > 20:
                _results.pop(0)
        finally:
            _running = False

    background_tasks.add_task(_task)
    return {"status": "started", "message": "Backtest running in background. Poll /api/backtest/results for results."}


@router.get("/results")
def get_results():
    """Return the most recent backtest results."""
    return {
        "running": _running,
        "count": len(_results),
        "results": list(reversed(_results)),
    }


@router.get("/results/latest")
def get_latest_result():
    if not _results:
        raise HTTPException(404, "No backtest results available yet.")
    return _results[-1]
