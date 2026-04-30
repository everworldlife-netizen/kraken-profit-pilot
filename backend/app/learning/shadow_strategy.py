class ShadowStrategy:
    def __init__(self, version: str, x_threshold: float = 60, risk_multiplier: float = 1):
        self.version = version
        self.x_threshold = x_threshold
        self.risk_multiplier = risk_multiplier
        self.trades: list[dict] = []

    def simulate(self, opportunity: dict) -> None:
        if opportunity.get("score", 0) >= self.x_threshold:
            self.trades.append({"pnl": 0.2 * self.risk_multiplier, "pair": opportunity.get("pair")})
