from collections import defaultdict, deque
from app.market.indicators import calculate_indicators


class MarketStore:
    def __init__(self) -> None:
        self.history: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=300))

    def add(self, pair: str, price: float) -> dict:
        self.history[pair].append(price)
        return calculate_indicators(list(self.history[pair]))
