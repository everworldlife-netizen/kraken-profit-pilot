"""
Freqtrade backtesting API routes.

Allows triggering a full backtest from the frontend or Claude Code CLI.
Results include profit factor, win rate, max drawdown, and trade count
— the same metrics the LearningEngine uses for strategy promotion.
"""

from __future__ import annotations

import asyncio
import re

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field, field_validator

from app.backtest.freqtrade_bridge import FreqtradeBacktestBridge, freqtrade_available
from app.config import get_settings

router = APIRouter(prefix="/api/backtest", tags=["backtest"])

_VALID_TIMEFRAMES = {"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "1w"}
_PAIR_RE = re.compile(r"^[A-Z0-9]{2,10}/[A-Z]{2,6}$")

# In-memory store of recent backtest results (last 20)
_results: list[dict] = []
_running = False
_run_lock = asyncio.Lock()


class BacktestRequest(BaseModel):
    pairs: list[str] = Field(default=["BTC/USDT", "ETH/USDT", "SOL/USDT"])
    timeframe: str = Field(default="5m", description="Freqtrade timeframe string (1m, 5m, 15m, 1h, 1d)")
    days: int = Field(default=30, ge=1, le=365, description="Number of historical days to test")
    stake_amount: float = Field(default=10.0, gt=0, le=100_000)
    max_open_trades: int = Field(default=8, ge=1, le=50)
    params: dict = Field(
        default_factory=dict,
        description="Strategy parameter overrides: ema_fast, ema_slow, rsi_threshold, sell_rsi_threshold, stoploss, minimal_roi",
    )

    @field_validator("timeframe")
    @classmethod
    def validate_timeframe(cls, v: str) -> str:
        if v not in _VALID_TIMEFRAMES:
            raise ValueError(f"timeframe must be one of {sorted(_VALID_TIMEFRAMES)}")
        return v

    @field_validator("pairs")
    @classmethod
    def validate_pairs(cls, pairs: list[str]) -> list[str]:
        for p in pairs:
            if not _PAIR_RE.match(p):
                raise ValueError(f"Invalid pair format: {p!r}. Expected e.g. BTC/USDT")
        return pairs

    def safe_params(self) -> dict:
        """Return params with all values coerced to their expected primitive types."""
        p = self.params
        return {
            "timeframe": self.timeframe,
            "stoploss": float(p.get("stoploss", -0.10)),
            "ema_fast": int(p.get("ema_fast", 20)),
            "ema_slow": int(p.get("ema_slow", 50)),
            "rsi_threshold": float(p.get("rsi_threshold", 35.0)),
            "sell_rsi_threshold": float(p.get("sell_rsi_threshold", 70.0)),
        }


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
    async with _run_lock:
        if _running:
            raise HTTPException(409, "A backtest is already running. Please wait for it to complete.")

    # Never pass real API keys to backtesting — only public OHLCV data is needed.
    bridge = FreqtradeBacktestBridge(
        pairs=req.pairs,
        exchange="kraken",
        api_key="",
        api_secret="",
    )

    async def _task():
        global _running
        async with _run_lock:
            _running = True
        try:
            result = await bridge.run(
                params=req.safe_params(),
                timeframe=req.timeframe,
                days=req.days,
                stake_amount=req.stake_amount,
                max_open_trades=req.max_open_trades,
            )
            summary = result.summary()
            # Strip stderr_excerpt from the public response to avoid leaking internals
            summary.pop("stderr_excerpt", None)
            entry = {
                "request": {k: v for k, v in req.model_dump().items() if k != "params"},
                "safe_params": req.safe_params(),
                "summary": summary,
            }
            _results.append(entry)
            if len(_results) > 20:
                _results.pop(0)
        finally:
            async with _run_lock:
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
