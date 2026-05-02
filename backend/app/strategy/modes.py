class StrategyMode:
    VALID = {"grid", "arbitrage", "hybrid", "copy_trade"}

    def __init__(self, value: str | None):
        normalized = (value or "hybrid").strip().lower()
        self.label = normalized if normalized in self.VALID else "hybrid"

    @property
    def grid_enabled(self) -> bool:
        return self.label in {"grid", "hybrid"}

    @property
    def arbitrage_enabled(self) -> bool:
        return self.label in {"arbitrage", "hybrid"}

    @property
    def copy_trade_enabled(self) -> bool:
        return self.label == "copy_trade"
