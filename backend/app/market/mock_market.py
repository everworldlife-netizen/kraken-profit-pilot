import random


class MockMarket:
    def __init__(self) -> None:
        self.prices = {"BTC/USD": 65000.0, "ETH/USD": 3200.0, "SOL/USD": 145.0}
        self.phase = 0

    def ticker(self, pair: str) -> dict:
        base = self.prices.setdefault(pair, 100.0)
        drift = 0.00025 if self.phase % 80 < 45 else -0.00018
        move = random.gauss(drift, 0.0025)
        last = max(base * (1 + move), 0.01)
        self.prices[pair] = last
        self.phase += 1
        spread = last * random.uniform(0.0002, 0.001)
        return {"pair": pair, "bid": last - spread / 2, "ask": last + spread / 2, "last": last, "spread_pct": spread / last * 100, "source": "mock/paper"}
