def calculate_profit_score(
    pair: str,
    ticker: dict,
    indicators: dict,
    regime: dict,
    x_signal: dict,
    session_mode: str = "profit_hunt",
    recent_win_rate: float = 0.52,
    pair_session_perf: float = 0,
) -> dict:
    spread_pct = ticker.get("spread_pct", 0)
    fee_pct = 0.26
    if x_signal.get("risk_alert"):
        return {"pair": pair, "score": 10, "action": "protect", "size_multiplier": 0, "explanation": "The bot is protecting positions because an X risk alert is active."}
    if regime["label"] == "danger":
        return {"pair": pair, "score": 18, "action": "protect", "size_multiplier": 0, "explanation": "The bot is protecting capital because market conditions are dangerous."}
    edge = max(0, abs(indicators["momentum_pct"]) + indicators["volatility_pct"] * 2 - spread_pct - fee_pct)
    buy_low = ticker["last"] <= indicators["support"] * 1.003
    trend_bonus = 12 if regime["label"] in {"sideways", "uptrend"} else -12
    x_score = x_signal.get("score", 50)
    if not x_signal or x_signal.get("provider_mock", False):
        # social_bonus zeroed - live X feed not connected
        social_bonus = 0
    else:
        social_bonus = 15 if x_score >= 70 else 6 if x_score >= 55 else -22
    win_bonus = (recent_win_rate - 0.5) * 30
    perf_penalty = min(15, abs(pair_session_perf) * 10) if pair_session_perf < 0 else 0
    score = max(0, min(100, 45 + edge * 8 + (14 if buy_low else -4) + trend_bonus + social_bonus + win_bonus - perf_penalty))
    if session_mode == "lock_gains":
        score -= 10
    if spread_pct + fee_pct > 0.65:
        return {"pair": pair, "score": min(score, 45), "action": "wait", "size_multiplier": 0, "explanation": "The bot is waiting because the profit edge is too small after fees and the buy/sell gap."}
    if score >= 80:
        action, size = "buy", 1.0
    elif score >= 65:
        action, size = "buy", 0.5
    else:
        action, size = "wait", 0.0
    if session_mode == "lock_gains":
        size *= 0.5
    reason = f"The bot is {action}ing {pair} because profit score is {score:.0f}, regime is {regime['label']}, and social signal strength is {x_score:.0f}."
    if action == "wait":
        reason = "The bot is waiting because the opportunity is not strong enough after risk, fees, spread, and social confirmation."
    return {"pair": pair, "score": round(score, 2), "action": action, "size_multiplier": size, "explanation": reason}

