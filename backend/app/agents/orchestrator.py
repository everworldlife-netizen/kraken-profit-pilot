"""
Agent Orchestrator — coordinates the Research Agent and Trading Agent in a
continuous async loop. Emits status events via the existing event_bus.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.agents.research_agent import ResearchAgent, TradingRecommendation
from app.agents.trading_agent import TradingAgent

log = logging.getLogger(__name__)


class OrchestratorState(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"


@dataclass
class OrchestratorStatus:
    state: OrchestratorState = OrchestratorState.STOPPED
    cycle: int = 0
    last_research_at: float | None = None
    last_trade_at: float | None = None
    last_recommendation: dict | None = None
    last_execution: dict | None = None
    errors: list[str] = field(default_factory=list)
    started_at: float | None = None
    research_interval_seconds: int = 300


_status = OrchestratorStatus()
_task: asyncio.Task | None = None
_research_agent: ResearchAgent | None = None
_trading_agent: TradingAgent | None = None
_start_lock = asyncio.Lock()


def get_status() -> dict:
    return {
        "state": _status.state.value,
        "cycle": _status.cycle,
        "last_research_at": _status.last_research_at,
        "last_trade_at": _status.last_trade_at,
        "last_recommendation": _status.last_recommendation,
        "last_execution": _status.last_execution,
        "recent_errors": _status.errors[-5:],
        "started_at": _status.started_at,
        "research_interval_seconds": _status.research_interval_seconds,
        "uptime_seconds": (time.time() - _status.started_at) if _status.started_at else 0,
    }


async def _agent_loop(interval: int) -> None:
    global _status
    _status.state = OrchestratorState.RUNNING
    _status.started_at = time.time()
    log.info("Agent orchestrator started (interval=%ds)", interval)

    try:
        while _status.state == OrchestratorState.RUNNING:
            _status.cycle += 1
            cycle = _status.cycle
            log.info("Orchestrator cycle %d starting", cycle)

            # --- Research phase ---
            recommendation: TradingRecommendation | None = None
            try:
                recommendation = await _research_agent.analyze()
                _status.last_research_at = time.time()
                if recommendation:
                    _status.last_recommendation = recommendation.to_dict()
            except Exception as e:
                msg = f"Cycle {cycle} research error: {e}"
                log.error(msg)
                _status.errors.append(msg)
                if len(_status.errors) > 50:
                    _status.errors.pop(0)

            # --- Execution phase ---
            if recommendation is not None:
                try:
                    result = await _trading_agent.execute(recommendation)
                    _status.last_trade_at = time.time()
                    _status.last_execution = result
                except Exception as e:
                    msg = f"Cycle {cycle} execution error: {e}"
                    log.error(msg)
                    _status.errors.append(msg)

            log.info("Orchestrator cycle %d complete — sleeping %ds", cycle, interval)
            await asyncio.sleep(interval)

    except asyncio.CancelledError:
        log.info("Agent orchestrator cancelled")
    except Exception as e:
        _status.state = OrchestratorState.ERROR
        _status.errors.append(f"Fatal: {e}")
        log.exception("Agent orchestrator fatal error")
    finally:
        if _status.state == OrchestratorState.RUNNING:
            _status.state = OrchestratorState.STOPPED
        log.info("Agent orchestrator stopped")


def start(
    broker: Any,
    market_client: Any = None,
    ccxt_client: Any = None,
    coinapi_client: Any = None,
    paper_mode: bool = True,
    research_interval_seconds: int = 300,
) -> dict:
    global _task, _research_agent, _trading_agent, _status

    # Use run_coroutine_threadsafe-safe check; Lock prevents concurrent starts.
    loop = asyncio.get_event_loop()
    if not _start_lock.locked() and _status.state in (OrchestratorState.RUNNING, OrchestratorState.STARTING):
        return {"ok": False, "error": "Orchestrator already running"}

    _research_agent = ResearchAgent(
        market_client=market_client,
        ccxt_client=ccxt_client,
        coinapi_client=coinapi_client,
    )
    _trading_agent = TradingAgent(
        broker=broker,
        market_client=market_client,
        paper_mode=paper_mode,
    )

    _status = OrchestratorStatus(
        state=OrchestratorState.STARTING,
        research_interval_seconds=research_interval_seconds,
    )

    loop = asyncio.get_event_loop()
    _task = loop.create_task(_agent_loop(research_interval_seconds))
    return {"ok": True, "message": f"Agent orchestrator starting (interval={research_interval_seconds}s, paper={paper_mode})"}


def stop() -> dict:
    global _task, _status
    if _task and not _task.done():
        _task.cancel()
        _status.state = OrchestratorState.STOPPED
        return {"ok": True, "message": "Agent orchestrator stopping"}
    return {"ok": False, "error": "Orchestrator is not running"}


def pause() -> dict:
    global _status
    if _status.state == OrchestratorState.RUNNING:
        _status.state = OrchestratorState.PAUSED
        return {"ok": True, "message": "Orchestrator paused — will resume on next cycle"}
    return {"ok": False, "error": f"Cannot pause from state: {_status.state.value}"}


def resume() -> dict:
    global _status
    if _status.state == OrchestratorState.PAUSED:
        _status.state = OrchestratorState.RUNNING
        return {"ok": True, "message": "Orchestrator resumed"}
    return {"ok": False, "error": f"Cannot resume from state: {_status.state.value}"}


def get_execution_history() -> list[dict]:
    if _trading_agent:
        return _trading_agent.get_execution_log()
    return []
