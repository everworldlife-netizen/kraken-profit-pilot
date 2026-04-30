def rank(strategies: list[dict]) -> list[dict]:
    return sorted(strategies, key=lambda s: (s.get("profit_factor", 0), -s.get("drawdown", 100)), reverse=True)
