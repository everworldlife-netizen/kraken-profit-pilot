from app.strategy.profit_score import calculate_profit_score


def base_inputs():
    ticker = {"last": 100, "bid": 99.95, "ask": 100.05, "spread_pct": 0.1}
    indicators = {"momentum_pct": 1.2, "volatility_pct": 1.0, "support": 100, "rsi14": 52, "ema20": 101, "ema50": 100, "ema200": 99}
    regime = {"label": "uptrend"}
    x = {"score": 78, "risk_alert": False}
    return ticker, indicators, regime, x


def test_high_score_when_trend_x_spread_volatility_align():
    ticker, indicators, regime, x = base_inputs()
    result = calculate_profit_score("SOL/USD", ticker, indicators, regime, x)
    assert result["score"] >= 65
    assert result["action"] in {"buy", "wait"}


def test_low_score_when_spread_fees_kill_edge():
    ticker, indicators, regime, x = base_inputs()
    ticker["spread_pct"] = 1.2
    result = calculate_profit_score("BTC/USD", ticker, indicators, regime, x)
    assert result["score"] <= 45
    assert result["action"] == "wait"


def test_protect_score_when_risk_alert_active():
    ticker, indicators, regime, x = base_inputs()
    x["risk_alert"] = True
    result = calculate_profit_score("ETH/USD", ticker, indicators, regime, x)
    assert result["action"] == "protect"
