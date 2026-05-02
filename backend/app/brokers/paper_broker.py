import uuid
from app.brokers.broker_base import BrokerBase


class PaperBroker(BrokerBase):
    def __init__(self, starting_balance: float):
        self.cash = starting_balance
        self.positions: dict[str, dict] = {}
        self.orders: list[dict] = []
        self.trades: list[dict] = []
        self.fee_pct = 0.0026

    def equity(self, prices: dict[str, float]) -> float:
        return self.cash + sum(pos["quantity"] * prices.get(pair, pos["avg_entry"]) for pair, pos in self.positions.items())

    async def place_order(self, pair: str, side: str, ordertype: str, volume: float, price: float | None, reason: str, timeinforce: str | None = None) -> dict:
        fill_price = float(price or 0)
        txid = f"paper-{uuid.uuid4().hex[:12]}"
        fee = fill_price * volume * self.fee_pct
        pnl = 0.0
        if side == "buy":
            cost = fill_price * volume + fee
            if cost > self.cash:
                raise RuntimeError("Paper order blocked because cash balance is too low.")
            pos = self.positions.setdefault(pair, {"quantity": 0.0, "avg_entry": fill_price})
            new_qty = pos["quantity"] + volume
            pos["avg_entry"] = ((pos["quantity"] * pos["avg_entry"]) + (volume * fill_price)) / new_qty
            pos["quantity"] = new_qty
            self.cash -= cost
        else:
            pos = self.positions.get(pair, {"quantity": 0.0, "avg_entry": fill_price})
            sell_qty = min(volume, pos["quantity"])
            pnl = (fill_price - pos["avg_entry"]) * sell_qty - fee
            pos["quantity"] -= sell_qty
            self.cash += fill_price * sell_qty - fee
        order = {"txid": txid, "pair": pair, "side": side, "ordertype": ordertype, "volume": volume, "price": fill_price, "status": "filled", "live": False, "reason": reason, "timeinforce": timeinforce}
        self.orders.append(order)
        self.trades.append({**order, "pnl": pnl})
        return order

    async def cancel_order(self, txid: str) -> dict:
        return {"txid": txid, "status": "cancelled", "live": False}
