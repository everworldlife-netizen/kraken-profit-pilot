from app.brokers.broker_base import BrokerBase
from app.config import Settings
from app.core.safety import SafetyState
from app.exchange.kraken_rest import KrakenRestClient, KrakenApiError
from app.strategy.risk_manager import RiskManager


MIN_ORDER_SIZES = {"BTC/USD": 0.00005, "ETH/USD": 0.002, "SOL/USD": 0.05}


class LiveBroker(BrokerBase):
    def __init__(self, settings: Settings, client: KrakenRestClient, risk_manager: RiskManager):
        self.settings = settings
        self.client = client
        self.risk_manager = risk_manager
        self.order_attempts: list[dict] = []

    def _guard_live(self) -> None:
        if self.settings.trading_mode.lower() != "live" or self.settings.live_trading is not True:
            raise KrakenApiError("Live order refused: TRADING_MODE=live and LIVE_TRADING=true are both required.")
        if SafetyState.emergency_stop:
            raise KrakenApiError("Live order refused: emergency stop is active.")
        if not self.settings.kraken_api_key or not self.settings.kraken_api_secret:
            raise KrakenApiError("Live order refused: Kraken API key and secret are required.")

    def _validate_min_size(self, pair: str, volume: float) -> None:
        minimum = MIN_ORDER_SIZES.get(pair, 0.0001)
        if volume < minimum:
            raise KrakenApiError(f"Live order refused: {pair} minimum order size is {minimum}.")

    async def place_order(self, pair: str, side: str, ordertype: str, volume: float, price: float | None, reason: str) -> dict:
        self._guard_live()
        self._validate_min_size(pair, volume)
        if ordertype == "market" and not self.settings.allow_market_orders:
            raise KrakenApiError("Live market order refused: ALLOW_MARKET_ORDERS is false.")
        if ordertype == "limit" and price is None:
            raise KrakenApiError("Live limit order refused: price is required.")
        attempt = {"pair": pair, "side": side, "ordertype": ordertype, "volume": volume, "price": price, "reason": reason}
        self.order_attempts.append(attempt)
        result = await self.client.add_order(pair=pair, side=side, ordertype=ordertype, volume=volume, price=price, validate=False)
        txid = ",".join(result.get("txid", []))
        if not txid:
            raise KrakenApiError(f"Kraken AddOrder did not return a txid: {result}")
        return {"txid": txid, "status": "submitted", "live": True, **attempt, "kraken": result}

    async def place_limit_buy(self, pair: str, volume: float, price: float, reason: str) -> dict:
        return await self.place_order(pair, "buy", "limit", volume, price, reason)

    async def place_limit_sell(self, pair: str, volume: float, price: float, reason: str) -> dict:
        return await self.place_order(pair, "sell", "limit", volume, price, reason)

    async def cancel_order(self, txid: str) -> dict:
        self._guard_live()
        return await self.client.cancel_order(txid)

    async def cancel_all_orders(self) -> dict:
        self._guard_live()
        return await self.client.cancel_all_orders()

    async def fetch_balances(self) -> dict:
        return await self.client.get_balance()

    async def fetch_open_orders(self) -> dict:
        return await self.client.get_open_orders()

    async def fetch_recent_trades(self) -> dict:
        return await self.client.get_recent_trades()
