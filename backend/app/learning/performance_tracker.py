class PerformanceTracker:
    def summarize(self, trades: list[dict]) -> dict:
        wins = [t for t in trades if t.get("pnl", 0) > 0]
        losses = [t for t in trades if t.get("pnl", 0) < 0]
        gross_profit = sum(t.get("pnl", 0) for t in wins)
        gross_loss = abs(sum(t.get("pnl", 0) for t in losses)) or 1
        return {"win_rate": len(wins) / len(trades) if trades else 0, "profit_factor": gross_profit / gross_loss, "trades": len(trades)}
