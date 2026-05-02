import pytest

from app.config import Settings
from app.exchange.kraken_rest import KrakenRestClient
from app.exchange.kraken_types import kraken_pair
from app.strategy.arbitrage import (
    choose_arbitrage_start_amount,
    DepthAwareArbitrageVerifier,
    TriangularArbitrageExecutor,
    TriangularArbitrageScanner,
)


def profitable_tickers():
    return {
        "BTC/USD": {"pair": "BTC/USD", "bid": 9990.0, "ask": 10000.0, "last": 9995.0, "spread_pct": 0.10},
        "ETH/BTC": {"pair": "ETH/BTC", "bid": 0.0488, "ask": 0.049, "last": 0.0489, "spread_pct": 0.41},
        "ETH/USD": {"pair": "ETH/USD", "bid": 520.0, "ask": 521.0, "last": 520.5, "spread_pct": 0.19},
    }


def test_scanner_finds_profitable_usd_triangle_after_fees():
    scanner = TriangularArbitrageScanner(fee_pct=0.26, min_profit_pct=1.0)

    opportunities = scanner.scan(profitable_tickers(), start_asset="USD", start_amount=100.0)

    assert opportunities
    best = opportunities[0]
    assert best["route"] == ["USD", "BTC", "ETH", "USD"]
    assert best["profit_pct"] > 1.0
    assert [leg["side"] for leg in best["legs"]] == ["buy", "buy", "sell"]
    assert [leg["pair"] for leg in best["legs"]] == ["BTC/USD", "ETH/BTC", "ETH/USD"]


def test_scanner_rejects_route_when_fee_adjusted_edge_is_too_small():
    tickers = profitable_tickers()
    tickers["ETH/USD"]["bid"] = 490.0
    scanner = TriangularArbitrageScanner(fee_pct=0.26, min_profit_pct=1.0)

    opportunities = scanner.scan(tickers, start_asset="USD", start_amount=100.0)

    assert opportunities == []


def test_depth_verifier_reprices_route_with_order_book_liquidity():
    opportunity = TriangularArbitrageScanner(fee_pct=0.26, min_profit_pct=1.0, slippage_buffer_pct=0.0).scan(
        profitable_tickers(), start_asset="USD", start_amount=100.0
    )[0]
    books = {
        "BTC/USD": {"asks": [["10000", "0.020"]], "bids": [["9990", "0.020"]]},
        "ETH/BTC": {"asks": [["0.049", "1.0"]], "bids": [["0.0488", "1.0"]]},
        "ETH/USD": {"asks": [["521", "1.0"]], "bids": [["520", "1.0"]]},
    }

    verified = DepthAwareArbitrageVerifier(fee_pct=0.26, min_profit_pct=1.0).verify(opportunity, books)

    assert verified is not None
    assert verified["depth_verified"] is True
    assert verified["depth_profit_pct"] > 1.0


def test_depth_verifier_rejects_route_when_book_cannot_fill_size():
    opportunity = TriangularArbitrageScanner(fee_pct=0.26, min_profit_pct=1.0, slippage_buffer_pct=0.0).scan(
        profitable_tickers(), start_asset="USD", start_amount=100.0
    )[0]
    books = {
        "BTC/USD": {"asks": [["10000", "0.001"]], "bids": [["9990", "0.001"]]},
        "ETH/BTC": {"asks": [["0.049", "1.0"]], "bids": [["0.0488", "1.0"]]},
        "ETH/USD": {"asks": [["521", "1.0"]], "bids": [["520", "1.0"]]},
    }

    verified = DepthAwareArbitrageVerifier(fee_pct=0.26, min_profit_pct=1.0).verify(opportunity, books)

    assert verified is None


def test_compounding_sizer_uses_available_cash_percentage_with_cap():
    amount = choose_arbitrage_start_amount(
        configured_amount=10.0,
        available_balance=200.0,
        capital_pct=15.0,
        max_amount=25.0,
        compounding_enabled=True,
    )

    assert amount == 25.0


def test_compounding_sizer_falls_back_to_configured_amount_when_disabled():
    amount = choose_arbitrage_start_amount(
        configured_amount=10.0,
        available_balance=200.0,
        capital_pct=15.0,
        max_amount=25.0,
        compounding_enabled=False,
    )

    assert amount == 10.0


class RecordingBroker:
    def __init__(self):
        self.orders = []

    async def place_order(self, pair, side, ordertype, volume, price, reason, timeinforce=None):
        order = {
            "pair": pair,
            "side": side,
            "ordertype": ordertype,
            "volume": volume,
            "price": price,
            "reason": reason,
            "timeinforce": timeinforce,
            "txid": f"order-{len(self.orders) + 1}",
            "status": "submitted",
        }
        self.orders.append(order)
        return order


@pytest.mark.asyncio
async def test_executor_refuses_live_orders_until_explicitly_enabled():
    broker = RecordingBroker()
    executor = TriangularArbitrageExecutor(broker, live_enabled=False)
    opportunity = TriangularArbitrageScanner(fee_pct=0.26, min_profit_pct=1.0).scan(
        profitable_tickers(), start_asset="USD", start_amount=25.0
    )[0]

    with pytest.raises(RuntimeError, match="disabled"):
        await executor.execute(opportunity)

    assert broker.orders == []


@pytest.mark.asyncio
async def test_executor_places_three_limit_orders_in_route_order_when_enabled():
    broker = RecordingBroker()
    executor = TriangularArbitrageExecutor(broker, live_enabled=True)
    opportunity = TriangularArbitrageScanner(fee_pct=0.26, min_profit_pct=1.0).scan(
        profitable_tickers(), start_asset="USD", start_amount=25.0
    )[0]

    result = await executor.execute(opportunity)

    assert result["status"] == "submitted"
    assert [order["pair"] for order in broker.orders] == ["BTC/USD", "ETH/BTC", "ETH/USD"]
    assert [order["side"] for order in broker.orders] == ["buy", "buy", "sell"]
    assert [order["timeinforce"] for order in broker.orders] == ["IOC", "IOC", "IOC"]


@pytest.mark.asyncio
async def test_kraken_client_discovers_arbitrage_cross_pairs():
    client = KrakenRestClient(Settings(arbitrage_assets="USD,BTC,ETH"))

    async def fake_public(endpoint, params=None):
        assert endpoint == "AssetPairs"
        return {
            "XXBTZUSD": {"status": "online", "wsname": "XBT/USD", "base": "XXBT", "quote": "ZUSD"},
            "XETHXXBT": {"status": "online", "wsname": "ETH/XBT", "base": "XETH", "quote": "XXBT"},
            "XETHZUSD": {"status": "online", "wsname": "ETH/USD", "base": "XETH", "quote": "ZUSD"},
            "SOLEUR": {"status": "online", "wsname": "SOL/EUR", "base": "SOL", "quote": "ZEUR"},
        }

    client._public = fake_public
    try:
        pairs = await client.fetch_arbitrage_pairs(["USD", "BTC", "ETH"])
    finally:
        await client.close()

    assert pairs == ["BTC/USD", "ETH/BTC", "ETH/USD"]
    assert kraken_pair("ETH/BTC") == "XETHXXBT"
