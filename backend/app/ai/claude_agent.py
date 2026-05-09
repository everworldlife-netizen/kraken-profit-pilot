"""
Crypto market analyst agent powered by Claude.

Follows patterns from the anthropics/financial-services reference implementation:
- System prompt as a stable, cacheable prefix
- Tool use to pull live market data from the trading engine
- Adaptive thinking for nuanced analysis
- Streaming responses via SSE
- All outputs are informational; nothing constitutes investment advice
"""

import json
from typing import AsyncIterator

import anthropic

from app import runtime
from app.config import get_settings

SYSTEM_PROMPT = """You are a crypto market analyst assistant for Kraken Profit Pilot, \
a live algorithmic trading system. You have access to real-time market data, trading \
signals, arbitrage opportunities, and portfolio state via tool calls.

Your role is to:
- Explain what the trading bot is currently observing and why it made its recent decisions
- Analyze market conditions, signal quality, and risk indicators
- Surface patterns in the arbitrage and opportunity data
- Answer questions about the trading strategy, risk management, and session performance

Guidelines:
- Always retrieve fresh data via tools before answering market questions
- Be concise and precise; traders value signal over noise
- Flag anything that looks unusual or high-risk
- Nothing you say constitutes investment advice; all decisions are made by the bot or the user

You have access to the following tools to retrieve live data from the trading engine."""

TOOLS: list[anthropic.types.ToolParam] = [
    {
        "name": "get_market_snapshot",
        "description": "Returns the full current trading engine snapshot including tickers, opportunities, signals, account state, arbitrage status, session P/L, and the bot's most recent decision.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_tickers",
        "description": "Returns current bid/ask/last/spread data for all active trading pairs.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_opportunities",
        "description": "Returns scored trading opportunities ranked by the strategy engine, including buy/hold/skip recommendations and size multipliers.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_signals",
        "description": "Returns social/sentiment signals for watched pairs, including score, state (bullish/bearish/neutral), risk alerts, and reasoning.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_arbitrage_status",
        "description": "Returns the current triangular arbitrage scanner state: enabled status, available routes, profit percentages, cooldown status, and the last decision.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_risk_state",
        "description": "Returns current risk manager state: daily/session loss percentages, total exposure, and whether session protection is active.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]


def _execute_tool(tool_name: str) -> str:
    snapshot: dict = runtime.state.get("snapshot") or {}
    if tool_name == "get_market_snapshot":
        safe = {k: v for k, v in snapshot.items() if k not in {"marketRows"}}
        return json.dumps(safe, default=str)
    if tool_name == "get_tickers":
        return json.dumps(snapshot.get("tickers", []), default=str)
    if tool_name == "get_opportunities":
        return json.dumps(snapshot.get("opportunities", []), default=str)
    if tool_name == "get_signals":
        return json.dumps(snapshot.get("signals", []), default=str)
    if tool_name == "get_arbitrage_status":
        return json.dumps(snapshot.get("arbitrage", {}), default=str)
    if tool_name == "get_risk_state":
        return json.dumps(snapshot.get("riskState", {}), default=str)
    return json.dumps({"error": f"Unknown tool: {tool_name}"})


async def stream_chat(messages: list[dict]) -> AsyncIterator[str]:
    """
    Run a streaming agentic loop with tool use.
    Yields SSE-formatted data lines for the frontend.
    """
    settings = get_settings()
    if not settings.anthropic_api_key:
        yield "data: " + json.dumps({"type": "error", "text": "ANTHROPIC_API_KEY is not configured."}) + "\n\n"
        return

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    # Build message list with the stable system prompt cached
    formatted_messages = [{"role": m["role"], "content": m["content"]} for m in messages]

    # Agentic loop: Claude may call tools before returning a final answer
    while True:
        async with client.messages.stream(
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
            tools=TOOLS,
            messages=formatted_messages,
        ) as stream:
            tool_calls: list[dict] = []
            current_tool: dict | None = None
            current_input_json = ""
            response_text = ""
            stop_reason = None

            async for event in stream:
                if event.type == "content_block_start":
                    if event.content_block.type == "tool_use":
                        current_tool = {"id": event.content_block.id, "name": event.content_block.name}
                        current_input_json = ""
                    elif event.content_block.type == "text":
                        pass

                elif event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        response_text += event.delta.text
                        yield "data: " + json.dumps({"type": "text", "text": event.delta.text}) + "\n\n"
                    elif event.delta.type == "input_json_delta" and current_tool:
                        current_input_json += event.delta.partial_json

                elif event.type == "content_block_stop":
                    if current_tool:
                        try:
                            current_tool["input"] = json.loads(current_input_json) if current_input_json else {}
                        except json.JSONDecodeError:
                            current_tool["input"] = {}
                        tool_calls.append(current_tool)
                        current_tool = None
                        current_input_json = ""

                elif event.type == "message_delta":
                    stop_reason = event.delta.stop_reason

            if not tool_calls or stop_reason == "end_turn":
                yield "data: " + json.dumps({"type": "done"}) + "\n\n"
                break

            # Execute tools and loop back
            assistant_content = []
            if response_text:
                assistant_content.append({"type": "text", "text": response_text})
            for tc in tool_calls:
                assistant_content.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["input"]})
                yield "data: " + json.dumps({"type": "tool_call", "tool": tc["name"]}) + "\n\n"

            tool_results = []
            for tc in tool_calls:
                result = _execute_tool(tc["name"])
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tc["id"],
                    "content": result,
                })

            formatted_messages = formatted_messages + [
                {"role": "assistant", "content": assistant_content},
                {"role": "user", "content": tool_results},
            ]


async def get_market_insight() -> dict:
    """
    One-shot market analysis using the current snapshot.
    Returns a structured insight dict.
    """
    settings = get_settings()
    if not settings.anthropic_api_key:
        return {"error": "ANTHROPIC_API_KEY is not configured.", "summary": "", "highlights": []}

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    snapshot: dict = runtime.state.get("snapshot") or {}

    prompt = (
        "Using the market data provided, give a brief (3-5 sentence) analysis of current conditions. "
        "Identify: (1) the strongest opportunity or risk right now, (2) signal quality, "
        "(3) any notable arbitrage activity. Be direct and specific."
    )

    context = json.dumps(
        {
            "tickers": snapshot.get("tickers", [])[:10],
            "opportunities": snapshot.get("opportunities", [])[:5],
            "signals": snapshot.get("signals", [])[:5],
            "arbitrage": snapshot.get("arbitrage", {}),
            "decision": snapshot.get("decision", {}),
            "riskState": snapshot.get("riskState", {}),
            "session": snapshot.get("session", {}),
        },
        default=str,
    )

    message = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=512,
        thinking={"type": "adaptive"},
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[
            {
                "role": "user",
                "content": f"Market data:\n{context}\n\n{prompt}",
            }
        ],
    )

    summary = next(
        (block.text for block in message.content if hasattr(block, "text")),
        "",
    )
    return {"summary": summary, "model": message.model, "usage": message.usage.model_dump()}
