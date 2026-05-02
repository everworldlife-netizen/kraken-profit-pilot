from app.learning.promotion_gate import promotion_eligible
from app.learning.performance_tracker import PerformanceTracker


class LearningEngine:
    def __init__(self) -> None:
        self.current = {"version": "v1.0", "profit_factor": 1.1, "drawdown": 1.5, "status": "promoted"}
        self.candidates = [
            {"version": "v1.1", "profit_factor": 1.24, "drawdown": 1.2, "shadow_trades": 18, "status": "testing", "lesson": "Testing wider SOL buy-low levels because volatility increased."},
            {"version": "v1.2", "profit_factor": 1.36, "drawdown": 1.3, "shadow_trades": 34, "status": "suggested", "lesson": "Eligible for review after stronger BTC and ETH shadow performance."},
        ]
        self.tracker = PerformanceTracker()
        self.live_trades: list[dict] = []
        self.lessons: list[str] = ["Waiting for live sell outcomes before changing strategy settings."]

    def record_live_trade(self, trade: dict) -> None:
        self.live_trades.append(trade)
        self.live_trades = self.live_trades[-200:]
        summary = self.tracker.summarize(self.live_trades)
        self.current = {
            **self.current,
            "profit_factor": round(summary["profit_factor"], 3),
            "win_rate": round(summary["win_rate"], 3),
            "live_trades": summary["trades"],
        }
        pair = trade.get("pair", "unknown")
        pnl = trade.get("pnl", 0)
        if pnl > 0:
            lesson = f"Learning: {pair} closed green; keeping quick-profit slices active."
        else:
            lesson = f"Learning: {pair} closed red; future entries need stronger score or cleaner spread."
        self.lessons.insert(0, lesson)
        self.lessons = self.lessons[:10]

    def snapshot(self) -> dict:
        rows = []
        for c in self.candidates:
            ok, reason = promotion_eligible(c, self.current)
            rows.append({**c, "eligible": ok, "reason": reason})
        return {"current": self.current, "strategies": rows, "liveTrades": self.live_trades[-20:], "lessons": self.lessons}
