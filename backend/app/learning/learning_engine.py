from app.learning.promotion_gate import promotion_eligible


class LearningEngine:
    def __init__(self) -> None:
        self.current = {"version": "v1.0", "profit_factor": 1.1, "drawdown": 1.5, "status": "promoted"}
        self.candidates = [
            {"version": "v1.1", "profit_factor": 1.24, "drawdown": 1.2, "shadow_trades": 18, "status": "testing", "lesson": "Testing wider SOL buy-low levels because volatility increased."},
            {"version": "v1.2", "profit_factor": 1.36, "drawdown": 1.3, "shadow_trades": 34, "status": "suggested", "lesson": "Eligible for review after stronger BTC and ETH shadow performance."},
        ]

    def snapshot(self) -> dict:
        rows = []
        for c in self.candidates:
            ok, reason = promotion_eligible(c, self.current)
            rows.append({**c, "eligible": ok, "reason": reason})
        return {"current": self.current, "strategies": rows}
