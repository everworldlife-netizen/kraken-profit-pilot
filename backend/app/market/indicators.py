def _ema(values: list[float], span: int) -> float:
    alpha = 2 / (span + 1)
    ema = values[0]
    for value in values[1:]:
        ema = alpha * value + (1 - alpha) * ema
    return ema


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    idx = int((len(ordered) - 1) * q)
    return ordered[idx]


def calculate_indicators(prices: list[float]) -> dict:
    values = [float(p) for p in prices]
    if len(values) < 3:
        last = float(values[-1]) if values else 0
        return {"ema20": last, "ema50": last, "ema200": last, "rsi14": 50, "volatility_pct": 0, "momentum_pct": 0, "rolling_high": last, "rolling_low": last, "support": last, "resistance": last}
    deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
    recent = deltas[-14:]
    avg_gain = sum(max(d, 0) for d in recent) / max(len(recent), 1)
    avg_loss = sum(max(-d, 0) for d in recent) / max(len(recent), 1) or 1e-9
    rsi = 100 - (100 / (1 + avg_gain / avg_loss))
    returns = [(values[i] / values[i - 1]) - 1 for i in range(1, len(values)) if values[i - 1] != 0][-20:]
    mean = sum(returns) / max(len(returns), 1)
    variance = sum((r - mean) ** 2 for r in returns) / max(len(returns), 1)
    window = values[-50:]
    return {
        "ema20": float(_ema(values, 20)),
        "ema50": float(_ema(values, 50)),
        "ema200": float(_ema(values, 200)),
        "rsi14": float(rsi),
        "volatility_pct": float((variance ** 0.5) * 100),
        "momentum_pct": float(((values[-1] / values[max(0, len(values) - 10)]) - 1) * 100),
        "rolling_high": float(max(window)),
        "rolling_low": float(min(window)),
        "support": float(_quantile(window, 0.2)),
        "resistance": float(_quantile(window, 0.8)),
    }
