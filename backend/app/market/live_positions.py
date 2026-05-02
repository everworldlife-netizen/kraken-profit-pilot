"""Tracks live crypto positions with cost basis.

On startup, seeds from Kraken TradesHistory so we know what we paid.
After each successful buy the engine records the fill; after each sell it clears it.
"""

import logging
import time

from app.config import get_settings

logger = logging.getLogger(__name__)


PAIR_CONFIG = {
    "BTC/USD": {
        "balance_key": "XXBT",
        "kraken_pairs": {"XXBTZUSD", "XBTUSD", "BTC/USD"},
    },
    "ETH/USD": {
        "balance_key": "XETH",
        "kraken_pairs": {"XETHZUSD", "ETHUSD", "ETH/USD"},
    },
    "SOL/USD": {
        "balance_key": "SOL",
        "kraken_pairs": {"SOLUSD", "SOL/USD"},
    },
}


class LivePositions:
    """In-memory position register for live trading."""

    def __init__(self, pair_list: list[str]) -> None:
        self.pair_list = pair_list
        self.pair_config = dict(PAIR_CONFIG)
        self._positions: dict[str, dict] = {}

    def configure_pairs(self, pair_list: list[str], pair_assets: dict[str, dict] | None = None) -> None:
        self.pair_list = pair_list
        if not pair_assets:
            return
        for pair, meta in pair_assets.items():
            codes = {str(code) for code in meta.get("kraken_codes", set()) if code}
            codes.add(pair)
            self.pair_config[pair] = {
                "balance_key": meta.get("balance_key", pair.split("/")[0]),
                "kraken_pairs": codes,
            }

    async def seed_from_kraken(self, fetch_balances, fetch_trades, prices: dict[str, float]) -> None:
        """Populate positions from Kraken balance + trade history.

        Uses trade history for cost basis when available; falls back to
        current market price so it does not create false profit triggers.
        """
        try:
            balances = await fetch_balances()
        except Exception as exc:
            logger.warning("LivePositions: could not fetch Kraken balances: %s", exc)
            return

        cost_basis: dict[str, tuple[float, float]] = {}
        try:
            history = await fetch_trades()
            trades = history.get("trades", {})
            for trade in trades.values():
                if trade.get("type") != "buy":
                    continue
                kraken_pair_code = trade.get("pair", "")
                for friendly, cfg in self.pair_config.items():
                    if friendly not in self.pair_list:
                        continue
                    if kraken_pair_code in cfg["kraken_pairs"]:
                        vol = float(trade.get("vol", 0))
                        cost = float(trade.get("cost", 0))
                        prev_cost, prev_vol = cost_basis.get(friendly, (0.0, 0.0))
                        cost_basis[friendly] = (prev_cost + cost, prev_vol + vol)
                        break
        except Exception as exc:
            logger.warning("LivePositions: could not fetch trade history: %s", exc)

        for friendly, cfg in self.pair_config.items():
            if friendly not in self.pair_list:
                continue
            try:
                amount = float(balances.get(cfg["balance_key"], 0) or 0)
            except (TypeError, ValueError):
                amount = 0.0
            if amount < 1e-8:
                continue
            position_value = amount * prices.get(friendly, 0.0)
            if position_value < get_settings().min_position_value_usd:
                continue
            total_cost, total_vol = cost_basis.get(friendly, (0.0, 0.0))
            if total_vol > 0 and total_cost > 0:
                avg_cost = total_cost / total_vol
            else:
                avg_cost = prices.get(friendly, 0.0)
                if avg_cost == 0:
                    continue
                logger.info(
                    "LivePositions: no trade history for %s, using market price $%.4f as cost basis",
                    friendly,
                    avg_cost,
                )
            self._positions[friendly] = {
                "amount": amount,
                "avg_cost": avg_cost,
                "buy_time": time.time(),
            }
            logger.info(
                "LivePositions: seeded %s - amount=%.8f avg_cost=$%.4f",
                friendly,
                amount,
                avg_cost,
            )

    def record_buy(self, pair: str, amount: float, price: float) -> None:
        """Merge a new fill into the running position."""
        if pair in self._positions:
            pos = self._positions[pair]
            total_cost = pos["avg_cost"] * pos["amount"] + price * amount
            total_amount = pos["amount"] + amount
            self._positions[pair] = {
                "amount": total_amount,
                "avg_cost": total_cost / total_amount,
                "buy_time": pos["buy_time"],
            }
        else:
            self._positions[pair] = {
                "amount": amount,
                "avg_cost": price,
                "buy_time": time.time(),
            }
        logger.info("LivePositions: recorded buy %s amount=%.8f @ $%.4f", pair, amount, price)

    def close(self, pair: str) -> dict | None:
        """Remove and return a position after a sell order is placed."""
        pos = self._positions.pop(pair, None)
        if pos:
            logger.info("LivePositions: closed position %s", pair)
        return pos

    def get(self, pair: str) -> dict | None:
        return self._positions.get(pair)

    def all_pairs(self) -> list[str]:
        return list(self._positions.keys())

    def snapshot(self) -> dict:
        return {pair: dict(pos) for pair, pos in self._positions.items()}
