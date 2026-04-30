def detect_regime(indicators: dict, spread_pct: float = 0) -> dict:
    ema20, ema50, ema200 = indicators["ema20"], indicators["ema50"], indicators["ema200"]
    rsi = indicators["rsi14"]
    vol = indicators["volatility_pct"]
    momentum = indicators["momentum_pct"]
    if spread_pct > 0.35 or vol > 3.5 or rsi < 20:
        return {"label": "danger", "confidence": 0.82, "explanation": "The bot sees unusual volatility or poor trade conditions, so it is protecting capital."}
    if vol > 2:
        return {"label": "high_volatility", "confidence": 0.72, "explanation": "The bot sees high volatility, so it is reducing trade size and requiring stronger profit scores."}
    if ema20 > ema50 > ema200 and momentum > 0:
        return {"label": "uptrend", "confidence": 0.78, "explanation": "The bot sees price trending upward, so it allows buy-low entries only when risk is controlled."}
    if ema20 < ema50 < ema200 and momentum < 0:
        return {"label": "downtrend", "confidence": 0.78, "explanation": "The bot sees a downtrend, so it is reducing new buys."}
    return {"label": "sideways", "confidence": 0.68, "explanation": "The bot sees a sideways market, so it is using buy-low/sell-high behavior."}
