import os

import pytest

from app.brokers.live_broker import LiveBroker
from app.config import Settings
from app.exchange.kraken_rest import KrakenRestClient
from app.strategy.risk_manager import RiskManager


@pytest.mark.asyncio
async def test_validate_order_live_path():
    if not os.environ.get("KRAKEN_API_KEY"):
        pytest.skip("KRAKEN_API_KEY is not set; skipping live Kraken validation test.")

    settings = Settings(
        trading_mode="live",
        live_trading=True,
        kraken_api_key=os.environ["KRAKEN_API_KEY"],
        kraken_api_secret=os.environ["KRAKEN_API_SECRET"],
    )
    client = KrakenRestClient(settings)
    risk_manager = RiskManager(settings)
    live_broker = LiveBroker(settings, client, risk_manager, validate_orders=True)
    try:
        response = await live_broker.place_order(
            pair="BTC/USD",
            side="buy",
            ordertype="limit",
            volume=0.001,
            price=1.00,
            reason="integration_test",
        )
    finally:
        await client.close()

    assert "txid" in response or response.get("status") == "validated"
