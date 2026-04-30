def trade_reason(action: str, pair: str, score: float) -> str:
    return f"The bot chose {action} for {pair} because the profit score was {score:.0f} and safety checks passed."
