from app.brokers.broker_base import BrokerBase
from app.config import Settings
from app.core.safety import SafetyState
from app.exchange.kraken_rest import KrakenRestClient, KrakenApiError
from app.strategy.risk_manager import RiskManager


FALLBACK_MIN_ORDER_SIZE = 0.0001


class LiveBroker(BrokerBase):
    def __init__(self, settings: Settings, client: KrakenRestClient, risk_manager: RiskManager, validate_orders: bool = False):
        self.settings = settings
        self.client = client
        self.risk_manager = risk_manager
        self.validate_orders = validate_orders
        self._pair_minimums: dict[str, float] | None = None
        self.order_attempts: list[dict] = []

    def _guard_live(self) -> None:
        if self.settings.trading_mode.lower() != "live" or self.settings.live_trading is not True:
            raise KrakenApiError("Live order refused: TRADING_MODE=live and LIVE_TRADING=true are both required.")
        if SafetyState.emergency_stop:
            raise KrakenApiError("Live order refused: emergency stop is active.")
        if not self.settings.kraken_api_key or not self.settings.kraken_api_secret:
            raise KrakenApiError("Live order refused: Kraken API key and secret are required.")

    async def _get_pair_minimums(self) -> dict[str, float]:
        if self._pair_minimums is None:
            self._pair_minimums = await self.client.fetch_pair_minimums()
        return self._pair_minimums

    async def _validate_min_size(self, pair: str, volume: float, price: float | None = None) -> None:
        minimums = await self._get_pair_minimums()
        min_vol = minimums.get(pair, FALLBACK_MIN_ORDER_SIZE)
        if volume < min_vol:
            raise KrakenApiError(
                f"Live order refused: {pair} minimum order volume is {min_vol} "
                f"(got {volume:.8f})."
            )
        # Also check minimum notional (costmin) if available
        costmins = getattr(self.client, "_pair_costmins", {})
        min_cost = costmins.get(pair)
        if min_cost and price:
            notional = volume * price
            if notional < min_cost:
                raise KrakenApiError(
                    f"Live order refused: {pair} minimum order cost is ${min_cost:.2f} "
                    f"(got ${notional:.2f}). Add funds or wait for a higher-conviction signal."
                )

    async def place_order(self, pair: str, side: str, ordertype: str, volume: float, price: float | None, reason: str, timeinforce: str | None = None) -> dict:
        self._guard_live()
        await self._validate_min_size(pair, volume, price)
        if ordertype == "market" and not self.settings.allow_market_orders:
            raise KrakenApiError("Live market order refused: ALLOW_MARKET_ORDERS is false.")
        if ordertype == "limit" and price is None:
            raise KrakenApiError("Live limit order refused: price is required.")
        attempt = {"pair": pair, "side": side, "ordertype": ordertype, "volume": volume, "price": price, "reason": reason, "timeinforce": timeinforce}
        self.order_attempts.append(attempt)
        result = await self.client.add_order(pair=pair, side=side, ordertype=ordertype, volume=volume, price=price, validate=self.validate_orders, timeinforce=timeinforce)
        txid = ",".join(result.get("txid", []))
        if self.validate_orders and not txid:
            return {"txid": "validate-only", "status": "validated", "live": True, **attempt, "kraken": result}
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
