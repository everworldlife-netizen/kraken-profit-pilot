from collections import defaultdict
from dataclasses import dataclass
from typing import Any


def choose_arbitrage_start_amount(
    *,
    configured_amount: float,
    available_balance: float,
    capital_pct: float,
    max_amount: float,
    compounding_enabled: bool,
) -> float:
    if not compounding_enabled:
        return max(0.0, configured_amount)
    if available_balance <= 0 or capital_pct <= 0:
        return 0.0
    amount = available_balance * (capital_pct / 100.0)
    if max_amount > 0:
        amount = min(amount, max_amount)
    return max(0.0, amount)


@dataclass(frozen=True)
class ConversionEdge:
    from_asset: str
    to_asset: str
    pair: str
    side: str
    price: float
    rate: float

    def build_leg(self, amount_in: float, amount_out: float) -> dict[str, Any]:
        base_asset = self.pair.split("/", 1)[0]
        volume = amount_out if self.side == "buy" else amount_in
        return {
            "pair": self.pair,
            "side": self.side,
            "price": self.price,
            "volume": volume,
            "volume_asset": base_asset,
            "from_asset": self.from_asset,
            "to_asset": self.to_asset,
            "amount_in": amount_in,
            "amount_out": amount_out,
        }


class TriangularArbitrageScanner:
    def __init__(
        self,
        *,
        fee_pct: float = 0.26,
        min_profit_pct: float = 0.35,
        slippage_buffer_pct: float = 0.05,
        max_spread_pct: float = 1.0,
    ):
        self.fee_multiplier = max(0.0, 1.0 - (fee_pct / 100.0))
        self.slippage_multiplier = max(0.0, 1.0 - (slippage_buffer_pct / 100.0))
        self.min_profit_pct = min_profit_pct
        self.max_spread_pct = max_spread_pct

    def scan(
        self,
        tickers: dict[str, dict],
        *,
        start_asset: str = "USD",
        start_amount: float = 100.0,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        if start_amount <= 0:
            return []

        start = self._normalize_asset(start_asset)
        graph = self._build_graph(tickers)
        opportunities: list[dict[str, Any]] = []

        for first in graph.get(start, []):
            if first.to_asset == start:
                continue
            for second in graph.get(first.to_asset, []):
                if second.to_asset in {start, first.to_asset}:
                    continue
                for third in graph.get(second.to_asset, []):
                    if third.to_asset != start:
                        continue
                    route = [start, first.to_asset, second.to_asset, start]
                    opportunities.append(self._evaluate_route(route, [first, second, third], start_amount))

        viable = [item for item in opportunities if item["profit_pct"] >= self.min_profit_pct]
        viable.sort(key=lambda item: item["profit_pct"], reverse=True)
        return viable[:limit]

    def _evaluate_route(self, route: list[str], edges: list[ConversionEdge], start_amount: float) -> dict[str, Any]:
        amount = start_amount
        legs: list[dict[str, Any]] = []
        for edge in edges:
            amount_out = amount * edge.rate
            legs.append(edge.build_leg(amount, amount_out))
            amount = amount_out
        profit = amount - start_amount
        profit_pct = (profit / start_amount) * 100.0
        return {
            "action": "arbitrage",
            "route": route,
            "route_label": " -> ".join(route),
            "start_asset": route[0],
            "start_amount": start_amount,
            "end_amount": amount,
            "profit": profit,
            "profit_pct": profit_pct,
            "legs": legs,
            "reason": f"Triangular Kraken arbitrage route {route[0]} -> {route[1]} -> {route[2]} -> {route[3]} shows {profit_pct:.2f}% edge after configured fees and slippage buffer.",
        }

    def _build_graph(self, tickers: dict[str, dict]) -> dict[str, list[ConversionEdge]]:
        graph: dict[str, list[ConversionEdge]] = defaultdict(list)
        for fallback_pair, ticker in tickers.items():
            pair = str(ticker.get("pair") or fallback_pair).upper()
            if "/" not in pair:
                continue
            base, quote = [self._normalize_asset(part) for part in pair.split("/", 1)]
            bid = self._positive_float(ticker.get("bid"))
            ask = self._positive_float(ticker.get("ask"))
            last = self._positive_float(ticker.get("last")) or ((bid + ask) / 2 if bid and ask else 0.0)
            if not bid or not ask or bid > ask:
                continue
            spread_pct = self._spread_pct(ticker, bid, ask, last)
            if spread_pct > self.max_spread_pct:
                continue
            multiplier = self.fee_multiplier * self.slippage_multiplier
            graph[base].append(
                ConversionEdge(
                    from_asset=base,
                    to_asset=quote,
                    pair=pair,
                    side="sell",
                    price=bid,
                    rate=bid * multiplier,
                )
            )
            graph[quote].append(
                ConversionEdge(
                    from_asset=quote,
                    to_asset=base,
                    pair=pair,
                    side="buy",
                    price=ask,
                    rate=(1.0 / ask) * multiplier,
                )
            )
        return graph

    def _spread_pct(self, ticker: dict, bid: float, ask: float, last: float) -> float:
        try:
            return float(ticker.get("spread_pct"))
        except (TypeError, ValueError):
            if last <= 0:
                return 999.0
            return ((ask - bid) / last) * 100.0

    def _positive_float(self, value: Any) -> float:
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            return 0.0
        return parsed if parsed > 0 else 0.0

    def _normalize_asset(self, asset: str) -> str:
        normalized = asset.upper().strip()
        return "BTC" if normalized == "XBT" else normalized


class DepthAwareArbitrageVerifier:
    def __init__(self, *, fee_pct: float = 0.26, min_profit_pct: float = 0.35, slippage_buffer_pct: float = 0.0):
        self.fee_multiplier = max(0.0, 1.0 - (fee_pct / 100.0))
        self.slippage_multiplier = max(0.0, 1.0 - (slippage_buffer_pct / 100.0))
        self.min_profit_pct = min_profit_pct

    def verify(self, opportunity: dict[str, Any], order_books: dict[str, dict]) -> dict[str, Any] | None:
        start_amount = float(opportunity["start_amount"])
        amount = start_amount
        depth_legs: list[dict[str, Any]] = []
        for leg in opportunity["legs"]:
            book = self._book_for_pair(order_books, str(leg["pair"]))
            if not book:
                return None
            if leg["side"] == "buy":
                filled = self._buy_base_with_quote(book, amount)
            else:
                filled = self._sell_base_for_quote(book, amount)
            if filled is None:
                return None
            raw_out, average_price = filled
            amount_out = raw_out * self.fee_multiplier * self.slippage_multiplier
            depth_legs.append({**leg, "depth_price": average_price, "depth_amount_out": amount_out})
            amount = amount_out
        profit = amount - start_amount
        profit_pct = (profit / start_amount) * 100.0 if start_amount else 0.0
        if profit_pct < self.min_profit_pct:
            return None
        return {
            **opportunity,
            "end_amount": amount,
            "profit": profit,
            "profit_pct": profit_pct,
            "legs": depth_legs,
            "depth_verified": True,
            "depth_profit": profit,
            "depth_profit_pct": profit_pct,
        }

    def _buy_base_with_quote(self, book: dict, quote_amount: float) -> tuple[float, float] | None:
        quote_remaining = quote_amount
        base_bought = 0.0
        quote_spent = 0.0
        for price, volume in self._levels(book, "asks"):
            quote_available = price * volume
            quote_used = min(quote_remaining, quote_available)
            if quote_used <= 0:
                continue
            base_bought += quote_used / price
            quote_spent += quote_used
            quote_remaining -= quote_used
            if quote_remaining <= 1e-12:
                return base_bought, quote_spent / base_bought
        return None

    def _sell_base_for_quote(self, book: dict, base_amount: float) -> tuple[float, float] | None:
        base_remaining = base_amount
        base_sold = 0.0
        quote_received = 0.0
        for price, volume in self._levels(book, "bids"):
            base_used = min(base_remaining, volume)
            if base_used <= 0:
                continue
            base_sold += base_used
            quote_received += base_used * price
            base_remaining -= base_used
            if base_remaining <= 1e-12:
                return quote_received, quote_received / base_sold
        return None

    def _book_for_pair(self, order_books: dict[str, dict], pair: str) -> dict | None:
        book = order_books.get(pair)
        if not book:
            return None
        if "asks" in book or "bids" in book:
            return book
        try:
            return next(iter(book.values()))
        except StopIteration:
            return None

    def _levels(self, book: dict, side: str) -> list[tuple[float, float]]:
        raw_levels = book.get(side) or book.get("a" if side == "asks" else "b") or []
        levels: list[tuple[float, float]] = []
        for row in raw_levels:
            try:
                price = float(row[0])
                volume = float(row[1])
            except (TypeError, ValueError, IndexError):
                continue
            if price > 0 and volume > 0:
                levels.append((price, volume))
        return levels


class TriangularArbitrageExecutor:
    def __init__(self, broker, *, live_enabled: bool):
        self.broker = broker
        self.live_enabled = live_enabled

    async def execute(self, opportunity: dict[str, Any]) -> dict[str, Any]:
        if not self.live_enabled:
            raise RuntimeError("Triangular arbitrage execution is disabled.")
        orders = []
        for leg in opportunity["legs"]:
            order = await self.broker.place_order(
                leg["pair"],
                leg["side"],
                "limit",
                leg["volume"],
                leg["price"],
                opportunity["reason"],
                timeinforce="IOC",
            )
            orders.append(order)
        return {"status": "submitted", "orders": orders, "opportunity": opportunity}
