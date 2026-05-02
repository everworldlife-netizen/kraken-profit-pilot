from app.strategy.copy_trade import (
    CopyTradeSignal,
    choose_copy_trade_candidate,
    copy_trade_notional,
    future_fun_edges_to_copy_signals,
)


def test_copy_trade_notional_scales_source_trade_with_cap():
    notional = copy_trade_notional(source_notional=500.0, scale_pct=10.0, max_notional=25.0, available_cash=100.0)

    assert notional == 25.0


def test_copy_trade_notional_never_exceeds_available_cash():
    notional = copy_trade_notional(source_notional=500.0, scale_pct=10.0, max_notional=100.0, available_cash=12.0)

    assert notional == 12.0


def test_choose_copy_trade_candidate_prefers_high_confidence_buy_signal():
    signals = [
        CopyTradeSignal(pair="ETH/USD", side="buy", source_notional=100.0, confidence=0.62, trader="alpha"),
        CopyTradeSignal(pair="BTC/USD", side="buy", source_notional=80.0, confidence=0.91, trader="bravo"),
    ]

    candidate = choose_copy_trade_candidate(signals, min_confidence=0.7)

    assert candidate is not None
    assert candidate.pair == "BTC/USD"
    assert candidate.trader == "bravo"


def test_choose_copy_trade_candidate_ignores_low_confidence_and_sells():
    signals = [
        CopyTradeSignal(pair="ETH/USD", side="sell", source_notional=100.0, confidence=0.95, trader="alpha"),
        CopyTradeSignal(pair="BTC/USD", side="buy", source_notional=80.0, confidence=0.4, trader="bravo"),
    ]

    assert choose_copy_trade_candidate(signals, min_confidence=0.7) is None


def test_future_fun_edges_become_copy_signals_from_wallet_confirmations():
    edges = {
        "BTC/USD": {
            "confirmations": [
                {"wallet": "0xabc", "score": 92, "source": "position_feed"},
                {"wallet": "0xdef", "score": 88, "source": "position_feed"},
            ],
            "exits": [],
            "risks": [],
        },
        "ETH/USD": {
            "confirmations": [{"wallet": "0xaaa", "score": 95, "source": "position_feed"}],
            "exits": [],
            "risks": [],
        },
    }

    signals = future_fun_edges_to_copy_signals(
        edges,
        min_confirming_wallets=2,
        default_source_notional=100.0,
    )

    assert len(signals) == 1
    assert signals[0].pair == "BTC/USD"
    assert signals[0].side == "buy"
    assert signals[0].confidence == 0.9
    assert signals[0].trader == "future_fun_wallet_cluster"


def test_future_fun_edges_ignore_risky_or_exit_heavy_pairs():
    edges = {
        "BTC/USD": {
            "confirmations": [
                {"wallet": "0xabc", "score": 92},
                {"wallet": "0xdef", "score": 88},
            ],
            "exits": [{"wallet": "0xexit", "score": 90}],
            "risks": [{"wallet": "0xrisk", "score": 91}],
        }
    }

    signals = future_fun_edges_to_copy_signals(
        edges,
        min_confirming_wallets=2,
        default_source_notional=100.0,
    )

    assert signals == []
