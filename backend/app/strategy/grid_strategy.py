from app.strategy.profit_score import calculate_profit_score


class GridStrategy:
    def choose(self, market_rows: list[dict], signals: dict[str, dict], session_mode: str) -> dict:
        scored = []
        for row in market_rows:
            scored.append(calculate_profit_score(row["pair"], row["ticker"], row["indicators"], row["regime"], signals.get(row["pair"], {}), session_mode=session_mode))
        scored.sort(key=lambda item: item["score"], reverse=True)
        return {"best": scored[0] if scored else None, "opportunities": scored}
