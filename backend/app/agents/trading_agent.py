"""
Trading Agent — receives TradingRecommendation objects from the Research Agent
and executes orders on Kraken using Claude claude-opus-4-7 with adaptive thinking.

The agent uses a tool-based agentic loop to:
1. Check current portfolio state and open positions
2. Evaluate whether the recommendation is safe to execute given risk limits
3. Size the position appropriately
4. Place the order and confirm execution
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import anthropic

from app.agents.research_agent import TradingRecommendation

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a disciplined crypto trading execution agent. You receive research
recommendations and execute trades on Kraken with strict risk management.

Your execution process:
1. Check current portfolio balance and open positions
2. Validate that the trade fits within risk limits
3. Calculate precise position size based on available capital and recommendation
4. Place the order (limit or market depending on urgency)
5. Confirm execution and log the result

Risk rules you MUST enforce:
- Never risk more than the recommended position_size_pct of available capital
- Always respect stop_loss levels
- Do not open a new position if > 60% of capital is already deployed
- Skip trades with confidence < 0.65
- In paper mode: simulate the trade and log it
- In live mode: only place real orders when explicitly authorized

After completing your analysis and execution, output a JSON summary:
```json
{
  "executed": true | false,
  "order_id": "string or null",
  "pair": "BTC/USD",
  "action": "buy | sell | hold",
  "size_usd": float,
  "price": float | null,
  "reason": "why executed or why skipped",
  "portfolio_after": {"total_usd": float, "deployed_pct": float}
}
```"""


def _build_execution_tools(broker: Any, market_client: Any) -> list[dict]:
    return [
        {
            "name": "get_portfolio",
            "description": "Get current portfolio: cash balance, open positions, total value, and deployed capital percentage.",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "get_open_positions",
            "description": "Get all currently open trading positions with pair, size, entry price, and unrealized P&L.",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "get_current_price",
            "description": "Get the current market price for a trading pair.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string", "description": "Trading pair e.g. BTC/USD"}
                },
                "required": ["pair"],
            },
        },
        {
            "name": "place_limit_buy",
            "description": "Place a limit buy order. Use this for entering long positions at a specific price.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string"},
                    "volume": {"type": "number", "description": "Quantity in base asset"},
                    "price": {"type": "number", "description": "Limit price in quote currency"},
                    "reason": {"type": "string", "description": "Brief reason for the trade"},
                },
                "required": ["pair", "volume", "price", "reason"],
            },
        },
        {
            "name": "place_limit_sell",
            "description": "Place a limit sell order. Use this for exiting long positions or entering short (sell) positions.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string"},
                    "volume": {"type": "number"},
                    "price": {"type": "number"},
                    "reason": {"type": "string"},
                },
                "required": ["pair", "volume", "price", "reason"],
            },
        },
        {
            "name": "place_market_buy",
            "description": "Place a market buy order for immediate execution (use sparingly — higher slippage).",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string"},
                    "volume": {"type": "number"},
                    "reason": {"type": "string"},
                },
                "required": ["pair", "volume", "reason"],
            },
        },
        {
            "name": "cancel_order",
            "description": "Cancel an open order by its order ID.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"}
                },
                "required": ["order_id"],
            },
        },
        {
            "name": "get_open_orders",
            "description": "List all currently open (unfilled) orders.",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
    ]


class TradingAgent:
    """
    Uses Claude claude-opus-4-7 to evaluate and execute trading recommendations
    from the Research Agent via an agentic tool loop.
    """

    def __init__(
        self,
        api_key: str,
        broker: Any,
        market_client: Any = None,
        paper_mode: bool = True,
    ):
        self._client = anthropic.Anthropic(api_key=api_key)
        self._broker = broker
        self._market_client = market_client
        self._paper_mode = paper_mode
        self._tools = _build_execution_tools(broker, market_client)
        self._execution_log: list[dict] = []

    async def _execute_tool(self, name: str, inputs: dict) -> str:
        try:
            if name == "get_portfolio":
                try:
                    balances = await self._broker.fetch_balances()
                    return json.dumps({"balances": balances, "paper_mode": self._paper_mode})
                except Exception as e:
                    return json.dumps({"error": str(e), "paper_mode": self._paper_mode})

            elif name == "get_open_positions":
                try:
                    orders = await self._broker.fetch_open_orders()
                    return json.dumps({"open_orders": orders})
                except Exception as e:
                    return json.dumps({"error": str(e)})

            elif name == "get_current_price":
                pair = inputs["pair"]
                try:
                    if self._market_client:
                        tickers = await self._market_client.get_tickers([pair])
                        ticker = tickers.get(pair, {})
                        return json.dumps(ticker)
                    return json.dumps({"error": "no market client"})
                except Exception as e:
                    return json.dumps({"error": str(e)})

            elif name == "place_limit_buy":
                if self._paper_mode:
                    result = {
                        "paper": True,
                        "simulated": True,
                        "pair": inputs["pair"],
                        "volume": inputs["volume"],
                        "price": inputs["price"],
                        "reason": inputs.get("reason", ""),
                        "order_id": f"paper-{int(time.time())}",
                    }
                    log.info("[PAPER] Limit buy %s %.6f @ %.4f", inputs["pair"], inputs["volume"], inputs["price"])
                    return json.dumps(result)
                result = await self._broker.place_limit_buy(
                    pair=inputs["pair"],
                    volume=inputs["volume"],
                    price=inputs["price"],
                    reason=inputs.get("reason", "agent"),
                )
                return json.dumps(result)

            elif name == "place_limit_sell":
                if self._paper_mode:
                    result = {
                        "paper": True,
                        "simulated": True,
                        "pair": inputs["pair"],
                        "volume": inputs["volume"],
                        "price": inputs["price"],
                        "reason": inputs.get("reason", ""),
                        "order_id": f"paper-{int(time.time())}",
                    }
                    log.info("[PAPER] Limit sell %s %.6f @ %.4f", inputs["pair"], inputs["volume"], inputs["price"])
                    return json.dumps(result)
                result = await self._broker.place_limit_sell(
                    pair=inputs["pair"],
                    volume=inputs["volume"],
                    price=inputs["price"],
                    reason=inputs.get("reason", "agent"),
                )
                return json.dumps(result)

            elif name == "place_market_buy":
                if self._paper_mode:
                    result = {
                        "paper": True,
                        "simulated": True,
                        "pair": inputs["pair"],
                        "volume": inputs["volume"],
                        "order_id": f"paper-{int(time.time())}",
                    }
                    log.info("[PAPER] Market buy %s %.6f", inputs["pair"], inputs["volume"])
                    return json.dumps(result)
                result = await self._broker.place_order(
                    pair=inputs["pair"],
                    side="buy",
                    ordertype="market",
                    volume=inputs["volume"],
                    price=None,
                    reason=inputs.get("reason", "agent"),
                )
                return json.dumps(result)

            elif name == "cancel_order":
                result = await self._broker.cancel_order(inputs["order_id"])
                return json.dumps(result)

            elif name == "get_open_orders":
                orders = await self._broker.fetch_open_orders()
                return json.dumps({"orders": orders})

            return json.dumps({"error": f"unknown tool: {name}"})

        except Exception as e:
            log.warning("Trading tool %s failed: %s", name, e)
            return json.dumps({"error": str(e)})

    def _parse_execution_result(self, text: str) -> dict:
        try:
            start = text.rfind("```json")
            end = text.rfind("```", start + 1)
            if start != -1 and end != -1:
                raw = text[start + 7:end].strip()
                return json.loads(raw)
        except Exception:
            pass
        return {"executed": False, "reason": "failed to parse agent response", "raw": text[:500]}

    async def execute(self, recommendation: TradingRecommendation) -> dict:
        """
        Run the trading agent agentic loop for a given recommendation.
        Returns an execution result dict.
        """
        log.info(
            "Trading Agent: evaluating %s %s (confidence=%.2f)",
            recommendation.action, recommendation.pair, recommendation.confidence,
        )

        rec_json = json.dumps(recommendation.to_dict(), indent=2)
        mode_note = "PAPER MODE — simulate all orders, do not place real trades." if self._paper_mode else "LIVE MODE — place real orders with care."

        user_message = (
            f"Execute this trading recommendation:\n\n{rec_json}\n\n"
            f"Mode: {mode_note}\n\n"
            "Steps:\n"
            "1. Fetch current portfolio state\n"
            "2. Get current price for the pair\n"
            "3. Validate risk limits (max 60% deployed, honor position_size_pct)\n"
            "4. Calculate exact volume to trade\n"
            "5. Place the order if conditions are met\n"
            "6. Output execution JSON summary\n\n"
            "If confidence < 0.65 or action == 'hold', skip and explain why."
        )

        messages: list[dict] = [{"role": "user", "content": user_message}]
        final_text = ""
        max_iterations = 8

        for iteration in range(max_iterations):
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda m=messages: self._client.messages.create(
                    model="claude-opus-4-7",
                    max_tokens=2048,
                    thinking={"type": "adaptive"},
                    system=[
                        {
                            "type": "text",
                            "text": SYSTEM_PROMPT,
                            "cache_control": {"type": "ephemeral"},
                        }
                    ],
                    tools=self._tools,
                    messages=m,
                ),
            )

            tool_uses = [b for b in response.content if b.type == "tool_use"]
            text_blocks = [b for b in response.content if b.type == "text"]
            if text_blocks:
                final_text = text_blocks[-1].text

            if response.stop_reason == "end_turn" or not tool_uses:
                break

            messages.append({"role": "assistant", "content": response.content})

            tool_results = []
            for tool_use in tool_uses:
                result = await self._execute_tool(tool_use.name, tool_use.input)
                log.debug("Trading tool %s → %s", tool_use.name, result[:200])
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": result,
                })

            messages.append({"role": "user", "content": tool_results})

        result = self._parse_execution_result(final_text)
        result["recommendation"] = recommendation.to_dict()
        result["timestamp"] = time.time()
        self._execution_log.append(result)
        if len(self._execution_log) > 100:
            self._execution_log.pop(0)

        log.info(
            "Trading Agent: executed=%s pair=%s reason=%s",
            result.get("executed"), result.get("pair"), result.get("reason", "")[:80],
        )
        return result

    def get_execution_log(self) -> list[dict]:
        return list(reversed(self._execution_log))
