"""
Research Agent — continuously analyzes crypto markets using Claude claude-opus-4-7 with
adaptive thinking and real market data tools, then emits structured TradingRecommendation
objects for the Trading Agent to act on.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import anthropic

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an elite crypto research agent with deep expertise in market microstructure,
technical analysis, on-chain signals, and risk management. Your job is to continuously analyze
cryptocurrency markets and produce clear, actionable trading recommendations.

You have access to real-time market data tools. Use them systematically:
1. Scan the top spot instruments for momentum/volume leaders
2. Fetch OHLCV data across multiple timeframes (1h, 4h, 1d) for candidate pairs
3. Check order book depth and spread to assess liquidity and entry quality
4. Review funding rates to gauge sentiment and crowding on futures
5. Pull recent news for macro catalysts

Output ONE structured JSON recommendation per analysis cycle with these exact fields:
{
  "pair": "BTC/USD",
  "action": "buy" | "sell" | "hold",
  "confidence": 0.0-1.0,
  "entry_price": float | null,
  "stop_loss_pct": float,
  "take_profit_pct": float,
  "position_size_pct": float,
  "timeframe": "scalp" | "swing" | "position",
  "reasoning": "concise explanation",
  "signals": {"momentum": ..., "volume": ..., "sentiment": ..., "liquidity": ...}
}

Rules:
- Only recommend pairs available on Kraken (USD base pairs preferred)
- confidence < 0.65 → action must be "hold"
- position_size_pct must be 1-20 (percent of available capital)
- stop_loss_pct must be negative (e.g., -1.5 means 1.5% below entry)
- take_profit_pct must be positive
- Always end your response with a valid JSON block wrapped in ```json ... ```"""


@dataclass
class TradingRecommendation:
    pair: str
    action: str  # buy | sell | hold
    confidence: float
    entry_price: float | None
    stop_loss_pct: float
    take_profit_pct: float
    position_size_pct: float
    timeframe: str
    reasoning: str
    signals: dict
    timestamp: float = field(default_factory=time.time)
    raw_response: str = ""

    def is_actionable(self) -> bool:
        return self.action in ("buy", "sell") and self.confidence >= 0.65

    def to_dict(self) -> dict:
        return {
            "pair": self.pair,
            "action": self.action,
            "confidence": self.confidence,
            "entry_price": self.entry_price,
            "stop_loss_pct": self.stop_loss_pct,
            "take_profit_pct": self.take_profit_pct,
            "position_size_pct": self.position_size_pct,
            "timeframe": self.timeframe,
            "reasoning": self.reasoning,
            "signals": self.signals,
            "timestamp": self.timestamp,
        }


def _build_tools(market_client: Any, ccxt_client: Any, coinapi_client: Any) -> list[dict]:
    """Build tool definitions that wrap the available market data clients."""
    return [
        {
            "name": "get_top_pairs",
            "description": "Get the top cryptocurrency pairs by 24h volume on Kraken. Returns price, volume, and 24h change for each pair.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Max pairs to return (default 20)", "default": 20}
                },
                "required": [],
            },
        },
        {
            "name": "get_ohlcv",
            "description": "Get OHLCV candlestick data for a trading pair. Returns open, high, low, close, volume for each candle.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string", "description": "Trading pair e.g. BTC/USD"},
                    "timeframe": {"type": "string", "description": "Candle interval: 1m, 5m, 15m, 1h, 4h, 1d", "default": "1h"},
                    "limit": {"type": "integer", "description": "Number of candles to return (default 48)", "default": 48},
                },
                "required": ["pair"],
            },
        },
        {
            "name": "get_order_book",
            "description": "Get the current order book (bids and asks) for a pair to assess liquidity and spread.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string", "description": "Trading pair e.g. ETH/USD"},
                    "depth": {"type": "integer", "description": "Order book depth (default 10)", "default": 10},
                },
                "required": ["pair"],
            },
        },
        {
            "name": "get_ticker",
            "description": "Get the current ticker (last price, bid, ask, 24h volume, 24h change) for a specific pair.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "pair": {"type": "string", "description": "Trading pair e.g. SOL/USD"}
                },
                "required": ["pair"],
            },
        },
        {
            "name": "get_funding_rates",
            "description": "Get perpetual futures funding rates for a symbol. Positive funding means longs pay shorts (bullish crowding). Use BTC, ETH, SOL etc.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "description": "Base asset symbol e.g. BTC"}
                },
                "required": ["symbol"],
            },
        },
        {
            "name": "get_news",
            "description": "Get recent crypto news and macro headlines that may impact prices.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Number of news items (default 10)", "default": 10}
                },
                "required": [],
            },
        },
    ]


class ResearchAgent:
    """
    Uses Claude claude-opus-4-7 with adaptive thinking to research crypto markets
    and emit TradingRecommendation objects.
    """

    def __init__(
        self,
        api_key: str,
        market_client: Any = None,
        ccxt_client: Any = None,
        coinapi_client: Any = None,
    ):
        self._client = anthropic.Anthropic(api_key=api_key)
        self._market_client = market_client
        self._ccxt_client = ccxt_client
        self._coinapi_client = coinapi_client
        self._tools = _build_tools(market_client, ccxt_client, coinapi_client)
        self._conversation: list[dict] = []
        self._cycle = 0

    async def _execute_tool(self, name: str, inputs: dict) -> str:
        """Dispatch tool calls to the underlying market data clients."""
        try:
            if name == "get_top_pairs":
                limit = inputs.get("limit", 20)
                if self._ccxt_client and getattr(self._ccxt_client, "available", False):
                    tickers = await self._ccxt_client.get_tickers([])
                    sorted_pairs = sorted(
                        tickers.items(),
                        key=lambda x: float(x[1].get("quote_volume", 0) or 0),
                        reverse=True,
                    )[:limit]
                    return json.dumps([{"pair": p, **v} for p, v in sorted_pairs])
                elif self._market_client:
                    tickers = await self._market_client.get_tickers([])
                    return json.dumps(tickers)
                return json.dumps({"error": "no market client available"})

            elif name == "get_ohlcv":
                pair = inputs["pair"]
                timeframe = inputs.get("timeframe", "1h")
                limit = inputs.get("limit", 48)
                if self._ccxt_client and getattr(self._ccxt_client, "available", False):
                    candles = await self._ccxt_client.get_ohlcv(pair, timeframe=timeframe, limit=limit)
                    return json.dumps(candles)
                elif self._market_client:
                    tf_map = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}
                    interval = tf_map.get(timeframe, 60)
                    candles = await self._market_client.get_ohlcv(pair, interval=interval, limit=limit)
                    return json.dumps(candles)
                return json.dumps({"error": "no market client available"})

            elif name == "get_order_book":
                pair = inputs["pair"]
                depth = inputs.get("depth", 10)
                if self._ccxt_client and getattr(self._ccxt_client, "available", False):
                    book = await self._ccxt_client.get_order_book(pair, limit=depth)
                elif self._market_client:
                    book = await self._market_client.get_order_book(pair, count=depth)
                else:
                    return json.dumps({"error": "no market client available"})
                bids = book.get("bids", [])[:depth]
                asks = book.get("asks", [])[:depth]
                spread_pct = 0.0
                if bids and asks:
                    best_bid = float(bids[0][0]) if isinstance(bids[0], (list, tuple)) else float(bids[0].get("price", 0))
                    best_ask = float(asks[0][0]) if isinstance(asks[0], (list, tuple)) else float(asks[0].get("price", 0))
                    if best_bid > 0:
                        spread_pct = round((best_ask - best_bid) / best_bid * 100, 4)
                return json.dumps({"bids": bids[:5], "asks": asks[:5], "spread_pct": spread_pct})

            elif name == "get_ticker":
                pair = inputs["pair"]
                if self._ccxt_client and getattr(self._ccxt_client, "available", False):
                    ticker = await self._ccxt_client.get_ticker(pair)
                elif self._coinapi_client and getattr(self._coinapi_client, "available", False):
                    ticker = await self._coinapi_client.get_ticker(pair)
                elif self._market_client:
                    tickers = await self._market_client.get_tickers([pair])
                    ticker = tickers.get(pair, {})
                else:
                    return json.dumps({"error": "no market client available"})
                return json.dumps(ticker)

            elif name == "get_funding_rates":
                symbol = inputs["symbol"].upper()
                # Try Kraken futures naming convention
                try:
                    if self._market_client:
                        # Proxy via OHLCV of spot as fallback since funding not always available
                        pass
                    return json.dumps({"symbol": symbol, "funding_rate": None, "note": "funding rate endpoint not configured"})
                except Exception as e:
                    return json.dumps({"error": str(e)})

            elif name == "get_news":
                limit = inputs.get("limit", 10)
                return json.dumps({"news": [], "note": "news endpoint not configured — focus on technical analysis"})

            return json.dumps({"error": f"unknown tool: {name}"})

        except Exception as e:
            log.warning("Tool %s failed: %s", name, e)
            return json.dumps({"error": str(e)})

    def _parse_recommendation(self, text: str) -> TradingRecommendation | None:
        """Extract the JSON recommendation from Claude's response."""
        try:
            start = text.rfind("```json")
            end = text.rfind("```", start + 1)
            if start != -1 and end != -1:
                raw = text[start + 7:end].strip()
            else:
                # fallback: find last { ... }
                start = text.rfind("{")
                end = text.rfind("}") + 1
                if start == -1:
                    return None
                raw = text[start:end]

            data = json.loads(raw)
            return TradingRecommendation(
                pair=data.get("pair", "BTC/USD"),
                action=data.get("action", "hold").lower(),
                confidence=float(data.get("confidence", 0.0)),
                entry_price=data.get("entry_price"),
                stop_loss_pct=float(data.get("stop_loss_pct", -1.5)),
                take_profit_pct=float(data.get("take_profit_pct", 2.0)),
                position_size_pct=float(data.get("position_size_pct", 5.0)),
                timeframe=data.get("timeframe", "swing"),
                reasoning=data.get("reasoning", ""),
                signals=data.get("signals", {}),
                raw_response=text,
            )
        except Exception as e:
            log.warning("Failed to parse recommendation: %s", e)
            return None

    async def analyze(self) -> TradingRecommendation | None:
        """
        Run one analysis cycle. Uses an agentic tool loop: Claude calls tools
        until it has enough data, then emits a structured recommendation.
        """
        self._cycle += 1
        log.info("Research Agent: starting analysis cycle %d", self._cycle)

        user_message = (
            f"Analysis cycle #{self._cycle}. Perform a thorough market scan now:\n"
            "1. Get the top 15 pairs by volume\n"
            "2. Select the 3 most promising candidates based on momentum\n"
            "3. Analyze OHLCV (1h and 4h) for each candidate\n"
            "4. Check order book depth and spread for your top pick\n"
            "5. Get the current ticker for your top pick\n"
            "6. Emit your structured JSON recommendation\n\n"
            "Be decisive. If market conditions are unclear, recommend 'hold' with your reasoning."
        )

        messages: list[dict] = [{"role": "user", "content": user_message}]

        final_text = ""
        max_iterations = 12

        for iteration in range(max_iterations):
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda m=messages: self._client.messages.create(
                    model="claude-opus-4-7",
                    max_tokens=4096,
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

            # Append assistant turn and execute tools
            messages.append({"role": "assistant", "content": response.content})

            tool_results = []
            for tool_use in tool_uses:
                result = await self._execute_tool(tool_use.name, tool_use.input)
                log.debug("Tool %s → %s", tool_use.name, result[:200])
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": result,
                })

            messages.append({"role": "user", "content": tool_results})

        if not final_text:
            log.warning("Research Agent: no text response after %d iterations", max_iterations)
            return None

        rec = self._parse_recommendation(final_text)
        if rec:
            log.info(
                "Research Agent: cycle %d → %s %s (confidence=%.2f)",
                self._cycle, rec.action, rec.pair, rec.confidence,
            )
        return rec
