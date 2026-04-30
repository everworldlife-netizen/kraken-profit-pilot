from sqlalchemy.orm import Session
from app.brokers.broker_base import BrokerBase
from app.models.db_models import Order


class ExecutionManager:
    def __init__(self, broker: BrokerBase, db: Session | None = None):
        self.broker = broker
        self.db = db

    async def execute(self, pair: str, side: str, price: float, notional: float, reason: str, live: bool) -> dict:
        MIN_NOTIONAL_USD = 5.0
        if notional < MIN_NOTIONAL_USD:
            raise ValueError(f"Order rejected: notional ${notional:.2f} is below minimum ${MIN_NOTIONAL_USD}")
        volume = max(notional / price, 0)
        order = await self.broker.place_order(pair=pair, side=side, ordertype="limit", volume=volume, price=price, reason=reason)
        if self.db is not None:
            self.db.add(Order(pair=pair, side=side, ordertype="limit", volume=volume, price=price, txid=order["txid"], status=order["status"], live=live, kind="order", payload=str(order)))
            self.db.commit()
        return order
