import asyncio
import json
import time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.core.event_bus import event_bus
from app.core.safety import SafetyState
from app.database import SessionLocal, init_db
from app.exchange.kraken_rest import KrakenRestClient
from app.market.market_data import MarketStore
from app.market.mock_market import MockMarket
from app.market.regime import detect_regime
from app.signals.x_mock_provider import MockXProvider
from app.signals.x_twikit_provider import TwikitProvider
from app.signals.x_browser_provider import XBrowserBridgeProvider
from app.signals.future_fun_provider import FutureFunProvider
from app.signals.x_playwright_scraper import scraper_loop, attach_buffer
from app.signals.sentiment import social_feed_startup_message
from app.strategy.grid_strategy import GridStrategy
from app.strategy.risk_manager import RiskManager
from app.strategy.session_manager import SessionManager
from app.strategy.sell_logic import evaluate_sell
from app.strategy.arbitrage import DepthAwareArbitrageVerifier, TriangularArbitrageExecutor, TriangularArbitrageScanner, choose_arbitrage_start_amount
from app.strategy.copy_trade import choose_copy_trade_candidate, copy_trade_notional, future_fun_edges_to_copy_signals, load_copy_trade_signals
from app.strategy.modes import StrategyMode
from app.market.live_positions import LivePositions
from app.brokers.paper_broker import PaperBroker
from app.brokers.live_broker import LiveBroker
from app.learning.learning_engine import LearningEngine
from app.models.db_models import Tick, Signal, Opportunity, BotEvent, Trade
from app.api import routes_status, routes_control, routes_settings, routes_journal, routes_signals, routes_learning, routes_x_bridge
from app.api import routes_hummingbot, routes_backtest
from app.api import routes_agents
from app.core.auth import require_write_token, ws_require_token
from app.exchange.ccxt_client import CCXTClient
from app.exchange.coinapi_client import CoinAPIClient
from app.hummingbot.hummingbot_client import HummingbotClient
from app import runtime


settings = get_settings()
strategy_mode = StrategyMode(settings.strategy_mode)
state = runtime.state
market = MockMarket()
store = MarketStore()
active_pair_list = settings.pair_list
signal_pair_list = settings.pair_list
active_arbitrage_pair_list: list[str] = []

# Optional extended market data clients (activated by MARKET_DATA_SOURCE setting)
ccxt_client = CCXTClient(settings)
coinapi_client = CoinAPIClient(settings)
hummingbot_client = HummingbotClient(settings)
routes_hummingbot.set_client(hummingbot_client)


def build_x_provider():
    cfg = get_settings()
    if cfg.x_provider == "future_fun":
        return FutureFunProvider(cfg)
    if cfg.x_provider == "x_browser":
        if not cfg.x_bridge_token:
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "X_BRIDGE_TOKEN is not set — /api/internal/x_push will reject all pushes. "
                "Set X_BRIDGE_TOKEN in .env to enable the browser bridge."
            )
        return XBrowserBridgeProvider()
    if (
        cfg.x_provider == "twikit"
        and cfg.x_username
        and cfg.x_email
        and cfg.x_password
    ):
        return TwikitProvider(
            username=cfg.x_username,
            email=cfg.x_email,
            password=cfg.x_password,
            cookies_file=cfg.x_cookies_file,
        )
    return MockXProvider()


x_provider = build_x_provider()
runtime.x_provider = x_provider
risk_manager = RiskManager(settings)
session_manager = SessionManager(settings.paper_starting_balance, settings.session_profit_target_pct, settings.daily_profit_target_pct, settings.max_session_loss_pct, settings.max_daily_loss_pct)
paper_broker = PaperBroker(settings.paper_starting_balance)
kraken_client = KrakenRestClient(settings)
live_broker = LiveBroker(settings, kraken_client, risk_manager)
arbitrage_scanner = TriangularArbitrageScanner(
    fee_pct=settings.arbitrage_taker_fee_pct,
    min_profit_pct=settings.arbitrage_min_profit_pct,
    slippage_buffer_pct=settings.arbitrage_slippage_buffer_pct,
    max_spread_pct=settings.arbitrage_max_spread_pct,
)
arbitrage_depth_verifier = DepthAwareArbitrageVerifier(
    fee_pct=settings.arbitrage_taker_fee_pct,
    min_profit_pct=settings.arbitrage_min_profit_pct,
    slippage_buffer_pct=settings.arbitrage_slippage_buffer_pct,
)
arbitrage_executor = TriangularArbitrageExecutor(live_broker, live_enabled=settings.live_enabled and settings.arbitrage_execute_live)
last_arbitrage_execution_ts = 0.0
learning = LearningEngine()
runtime.learning_engine = learning
runtime.paper_broker = paper_broker
runtime.live_broker = live_broker
runtime.kraken_client = kraken_client
runtime.ccxt_client = ccxt_client
runtime.coinapi_client = coinapi_client
strategy = GridStrategy()
live_positions = LivePositions(settings.pair_list)


def active_pairs() -> list[str]:
    return list(active_pair_list)


def active_signal_pairs() -> list[str]:
    if getattr(x_provider, "provider_name", "") == "future_fun":
        return active_pairs()
    return list(signal_pair_list)


def active_arbitrage_pairs() -> list[str]:
    return list(active_arbitrage_pair_list)


def copy_trade_signal_path() -> str:
    from pathlib import Path
    configured = Path(settings.copy_trade_signals_file)
    if configured.is_absolute():
        return str(configured)
    return str(Path(__file__).resolve().parents[1] / configured)


async def copy_trade_signals_for_pairs(pairs: list[str]):
    if not strategy_mode.copy_trade_enabled:
        return []
    if settings.copy_trade_source.lower() == "future_fun":
        provider = x_provider if getattr(x_provider, "provider_name", "") == "future_fun" else FutureFunProvider(settings)
        try:
            await provider.latest(pairs)
            return future_fun_edges_to_copy_signals(
                getattr(provider, "last_pair_edges", {}),
                min_confirming_wallets=settings.future_fun_min_confirming_wallets,
                default_source_notional=settings.copy_trade_future_fun_source_notional,
            )
        finally:
            if provider is not x_provider and hasattr(provider, "close"):
                await provider.close()
    return load_copy_trade_signals(copy_trade_signal_path())


def update_signal_watchlist(opportunities: list[dict]) -> None:
    global signal_pair_list
    if getattr(x_provider, "provider_name", "") == "future_fun":
        signal_pair_list = active_pairs()
        return
    watched: list[str] = []
    for pair in live_positions.all_pairs():
        watched.append(pair)
    for item in opportunities:
        if item.get("action") == "buy" or item.get("score", 0) >= 60:
            watched.append(item["pair"])
        if len(dict.fromkeys(watched)) >= settings.social_signal_watchlist_limit:
            break
    for pair in settings.pair_list:
        watched.append(pair)
    signal_pair_list = list(dict.fromkeys(watched))[:settings.social_signal_watchlist_limit]


def _tradable_notional_for_pair(pair: str, ticker: dict, pair_minimums: dict[str, float]) -> tuple[bool, float, str]:
    """Return whether the current fixed slice can trade this pair on Kraken."""
    notional = settings.live_order_notional_usd
    ask = float(ticker.get("ask", 0) or 0)
    if ask <= 0:
        return False, notional, f"{pair} skipped: no valid ask price."
    if float(ticker.get("spread_pct", 999) or 999) > settings.max_entry_spread_pct:
        return False, notional, f"{pair} skipped: buy/sell gap {ticker.get('spread_pct', 0):.2f}% is above {settings.max_entry_spread_pct:.2f}%."
    if float(ticker.get("volume_24h", 0) or 0) * ask < settings.min_24h_volume_usd:
        return False, notional, f"{pair} skipped: 24h dollar volume is below ${settings.min_24h_volume_usd:.0f}."
    min_volume = pair_minimums.get(pair, 0.0)
    min_cost = getattr(kraken_client, "_pair_costmins", {}).get(pair, 0.0) or 0.0
    min_notional = max(min_cost, min_volume * ask)
    if min_notional > notional:
        return False, notional, f"{pair} skipped: Kraken minimum is about ${min_notional:.2f}, above the ${notional:.2f} trade slice."
    return True, notional, "Tradable with current fixed slice."


async def configure_pair_universe() -> None:
    global active_pair_list, active_arbitrage_pair_list
    if not settings.trade_all_kraken_usd_pairs:
        active_pair_list = settings.pair_list
        live_positions.configure_pairs(active_pair_list, kraken_client.pair_assets())
    else:
        try:
            discovered = await kraken_client.fetch_tradable_usd_pairs()
            if settings.kraken_pair_scan_limit > 0:
                discovered = discovered[:settings.kraken_pair_scan_limit]
            if discovered:
                active_pair_list = discovered
                live_positions.configure_pairs(active_pair_list, kraken_client.pair_assets())
                print(f"Kraken pair universe: scanning {len(active_pair_list)} USD spot pair(s) from AssetPairs", flush=True)
            else:
                active_pair_list = settings.pair_list
        except Exception as exc:
            print(f"Kraken pair universe fallback: {exc}", flush=True)
            active_pair_list = settings.pair_list
    if settings.arbitrage_enabled:
        try:
            arbitrage_pairs = await kraken_client.fetch_arbitrage_pairs(settings.arbitrage_asset_list)
            if settings.arbitrage_pair_scan_limit > 0:
                arbitrage_pairs = arbitrage_pairs[:settings.arbitrage_pair_scan_limit]
            active_arbitrage_pair_list = arbitrage_pairs
            print(f"Kraken arbitrage universe: scanning {len(active_arbitrage_pair_list)} cross pair(s)", flush=True)
        except Exception as exc:
            active_arbitrage_pair_list = settings.pair_list
            print(f"Kraken arbitrage universe fallback: {exc}", flush=True)
    else:
        active_arbitrage_pair_list = []
    live_positions.configure_pairs(active_pair_list, kraken_client.pair_assets())


def _base_currency_keys(base_currency: str) -> list[str]:
    currency = base_currency.upper()
    aliases = {
        "USD": ["ZUSD", "USD"],
        "EUR": ["ZEUR", "EUR"],
        "GBP": ["ZGBP", "GBP"],
        "CAD": ["ZCAD", "CAD"],
    }
    return aliases.get(currency, [currency])


async def fetch_live_account(prices: dict[str, float]) -> tuple[float, float, str]:
    """Single Kraken round-trip: returns (free_usd_cash, total_equity_usd, source_label).

    free_usd_cash  - USD available for new orders (total USD minus open buy-order reserves)
    total_equity   - Full portfolio value: USD + crypto holdings at current prices
    """
    try:
        balances = await live_broker.fetch_balances()
    except Exception as exc:
        return 0.0, 0.0, f"Balance unavailable: {exc}"

    # USD cash
    usd_cash = 0.0
    for key in _base_currency_keys(settings.base_currency):
        try:
            usd_cash += float(balances.get(key, 0) or 0)
        except (TypeError, ValueError):
            pass

    # Crypto holdings value for every active pair.
    crypto_value = 0.0
    seen_balance_keys: set[str] = set()
    for friendly_pair, meta in live_positions.pair_config.items():
        if friendly_pair not in active_pairs():
            continue
        bal_key = meta.get("balance_key", friendly_pair.split("/")[0])
        if bal_key in seen_balance_keys:
            continue
        seen_balance_keys.add(bal_key)
        try:
            coin_bal = float(balances.get(bal_key, 0) or 0)
            if coin_bal > 0 and friendly_pair in prices:
                crypto_value += coin_bal * prices[friendly_pair]
        except (TypeError, ValueError):
            pass

    total_equity = usd_cash + crypto_value

    # Subtract reserved funds from open buy orders to get free cash
    reserved = 0.0
    n_open = 0
    label = "Kraken USD (free cash)"
    try:
        open_orders = await live_broker.fetch_open_orders()
        n_open = len(open_orders.get("open", {}))
        for order_data in open_orders.get("open", {}).values():
            try:
                descr = order_data.get("descr", {})
                if descr.get("type") == "buy":
                    remaining = float(order_data.get("vol", 0)) - float(order_data.get("vol_exec", 0))
                    limit_price = float(descr.get("price", 0))
                    if remaining > 0 and limit_price > 0:
                        reserved += remaining * limit_price
            except (ValueError, TypeError):
                pass
        if reserved > 0:
            label = f"Kraken USD (${reserved:.2f} in {n_open} open order(s))"
    except Exception:
        pass

    free_cash = max(0.0, usd_cash - reserved)
    return free_cash, total_equity, label


async def engine_loop() -> None:
    import traceback
    global last_arbitrage_execution_ts
    state["running"] = True
    # Warmup: skip sell evaluations for the first N loops so indicators stabilise.
    # With LOOP_SECONDS=10 and WARMUP_LOOPS=6 that's 60 seconds of data collection.
    WARMUP_LOOPS = 6
    loop_count = 0
    while state["running"]:
        loop_count += 1
        db = SessionLocal()
        try:
            prices, rows = {}, []
            live_balance = settings.paper_starting_balance
            live_balance_reason = "Paper starting balance"
            # Fetch prices first so fetch_live_account can value crypto holdings.
            pair_list = active_pairs()
            arbitrage_pair_list = active_arbitrage_pairs() if settings.arbitrage_enabled and strategy_mode.arbitrage_enabled else []
            copy_signal_pairs = pair_list if settings.copy_trade_source.lower() == "future_fun" else []
            copy_trade_signals = await copy_trade_signals_for_pairs(copy_signal_pairs)
            copy_trade_pairs = [signal.pair for signal in copy_trade_signals]
            market_data_pairs = list(dict.fromkeys(pair_list + arbitrage_pair_list + copy_trade_pairs))
            signal_pairs_before_scan = active_signal_pairs()
            signals_list = await x_provider.latest(signal_pairs_before_scan)
            if not signals_list and x_provider.provider_name != "mock":
                signals_list = await MockXProvider().latest(signal_pairs_before_scan)
            signals = {s.pair: s.model_dump() for s in signals_list}
            try:
                if settings.market_data_source == "ccxt" and ccxt_client.available:
                    ticker_batch = await ccxt_client.get_tickers(market_data_pairs)
                elif settings.market_data_source == "coinapi" and coinapi_client.available:
                    ticker_batch = {}
                    for _p in market_data_pairs:
                        try:
                            ticker_batch[_p] = await coinapi_client.get_ticker(_p)
                        except Exception:
                            pass
                else:
                    ticker_batch = await kraken_client.get_tickers(market_data_pairs)
            except Exception:
                ticker_batch = {}
            for pair in pair_list:
                try:
                    ticker = ticker_batch.get(pair) or await kraken_client.get_ticker(pair)
                except Exception:
                    ticker = market.ticker(pair)
                prices[pair] = ticker["last"]
                indicators = store.add(pair, ticker["last"])
                regime = detect_regime(indicators, ticker["spread_pct"])
                rows.append({"pair": pair, "ticker": ticker, "indicators": indicators, "regime": regime})
                db.add(Tick(kind="tick", pair=pair, price=ticker["last"], payload=json.dumps({"ticker": ticker, "indicators": indicators, "regime": regime})))
            if settings.live_enabled:
                # Single round-trip: free USD cash + total portfolio equity.
                live_balance, equity, live_balance_reason = await fetch_live_account(prices)
                # Seed position tracker from Kraken on very first loop.
                if session_manager.state.start_equity == settings.paper_starting_balance:
                    await live_positions.seed_from_kraken(
                        live_broker.fetch_balances,
                        live_broker.fetch_recent_trades,
                        prices,
                    )
                    session_manager.state.start_equity = equity
            else:
                live_balance = settings.paper_starting_balance
                live_balance_reason = "Paper starting balance"
                equity = paper_broker.equity(prices)
            session = session_manager.update(equity)
            session_pnl_pct = ((session.current_equity / session.start_equity) - 1) * 100 if session.start_equity else 0
            risk_manager.session_loss_pct = session_pnl_pct
            arbitrage_start_amount = choose_arbitrage_start_amount(
                configured_amount=settings.arbitrage_start_amount,
                available_balance=live_balance if settings.live_enabled else paper_broker.cash,
                capital_pct=settings.arbitrage_capital_pct,
                max_amount=settings.arbitrage_max_start_amount,
                compounding_enabled=settings.arbitrage_compound_sizing,
            )
            arbitrage_opportunities: list[dict] = []
            arbitrage_decision = {"action": "disabled", "reason": "Triangular arbitrage scanning is disabled."}
            arbitrage_executed = False
            if settings.arbitrage_enabled and strategy_mode.arbitrage_enabled:
                arbitrage_tickers = {pair: ticker_batch[pair] for pair in arbitrage_pair_list if pair in ticker_batch}
                arbitrage_opportunities = arbitrage_scanner.scan(
                    arbitrage_tickers,
                    start_asset=settings.arbitrage_start_asset,
                    start_amount=arbitrage_start_amount,
                )
                if arbitrage_opportunities:
                    best_arbitrage = arbitrage_opportunities[0]
                    arbitrage_decision = {
                        "action": "candidate",
                        "reason": best_arbitrage["reason"],
                        "route": best_arbitrage["route"],
                        "profit_pct": best_arbitrage["profit_pct"],
                        "start_amount": arbitrage_start_amount,
                    }
                    cooldown_left = settings.arbitrage_cooldown_seconds - (time.time() - last_arbitrage_execution_ts)
                    if not settings.live_enabled:
                        arbitrage_decision["reason"] = "Paper/dry run: candidate found, but live mode is disabled."
                    elif not settings.arbitrage_execute_live:
                        arbitrage_decision["reason"] = "Dry run: set ARBITRAGE_EXECUTE_LIVE=true to submit live IOC limit orders."
                    elif SafetyState.emergency_stop:
                        arbitrage_decision["reason"] = "Blocked because emergency stop is active."
                    elif session.mode in {"danger_pause", "stopped"}:
                        arbitrage_decision["reason"] = f"Blocked because session mode is {session.mode}."
                    elif live_balance < arbitrage_start_amount:
                        arbitrage_decision["reason"] = f"Blocked because available {settings.base_currency} cash is below arbitrage start amount."
                    elif cooldown_left > 0:
                        arbitrage_decision["reason"] = f"Cooling down for {cooldown_left:.0f}s before the next arbitrage attempt."
                    else:
                        try:
                            if settings.arbitrage_depth_verify_live:
                                order_books = {}
                                for leg in best_arbitrage["legs"]:
                                    order_books[leg["pair"]] = await kraken_client.get_order_book(leg["pair"], count=25)
                                verified_arbitrage = arbitrage_depth_verifier.verify(best_arbitrage, order_books)
                                if verified_arbitrage is None:
                                    arbitrage_decision = {"action": "blocked", "reason": "Depth verification rejected the route at the current trade size."}
                                    raise RuntimeError(arbitrage_decision["reason"])
                                best_arbitrage = verified_arbitrage
                            arbitrage_result = await arbitrage_executor.execute(best_arbitrage)
                            last_arbitrage_execution_ts = time.time()
                            arbitrage_executed = True
                            arbitrage_decision = {
                                "action": "executed",
                                "reason": best_arbitrage["reason"],
                                "route": best_arbitrage["route"],
                                "profit_pct": best_arbitrage["profit_pct"],
                                "start_amount": arbitrage_start_amount,
                                "order_count": len(arbitrage_result["orders"]),
                            }
                            db.add(BotEvent(kind="arbitrage", payload=json.dumps(arbitrage_decision, default=str)))
                        except Exception as exc:
                            arbitrage_decision = {"action": "blocked", "reason": f"Arbitrage order blocked or failed: {exc}"}
                else:
                    arbitrage_decision = {
                        "action": "wait",
                        "reason": "No triangular Kraken route clears the configured net-profit threshold.",
                        "start_amount": arbitrage_start_amount,
                    }
            copy_trade_candidate = choose_copy_trade_candidate(copy_trade_signals, min_confidence=settings.copy_trade_min_confidence) if strategy_mode.copy_trade_enabled else None
            copy_trade_decision = {
                "action": "disabled" if not strategy_mode.copy_trade_enabled else "wait",
                "reason": "Copy trade mode is disabled." if not strategy_mode.copy_trade_enabled else "No copy-trade signal clears the confidence threshold.",
                "signalCount": len(copy_trade_signals),
            }

            # ------------------------------------------------------------------
            # SELL LOGIC - evaluate each live position for exit before buying more.
            # Stop-loss protection must run immediately; sell_logic handles hold timers.
            # ------------------------------------------------------------------
            sell_decision: dict | None = None
            if settings.live_enabled and strategy_mode.grid_enabled:
                for held_pair in list(live_positions.all_pairs()):
                    row = next((r for r in rows if r["pair"] == held_pair), None)
                    if not row:
                        continue
                    position = live_positions.get(held_pair)
                    if not position:
                        continue
                    sell_eval = evaluate_sell(
                        pair=held_pair,
                        position=position,
                        current_price=row["ticker"]["bid"],  # sell at bid
                        x_signal=signals.get(held_pair, {}),
                        regime=row["regime"],
                        session_mode=session.mode,
                    )
                    if sell_eval["action"] == "sell":
                        sell_volume = position["amount"]
                        try:
                            # Sells always execute - the risk manager is for buys only.
                            # evaluate_sell() already checked regime/signal quality.
                            sell_order = await live_broker.place_order(
                                held_pair, "sell", "limit",
                                sell_volume, row["ticker"]["bid"],
                                sell_eval["reason"],
                            )
                            closed_position = live_positions.close(held_pair) or position
                            pnl = (row["ticker"]["bid"] - closed_position["avg_cost"]) * closed_position["amount"]
                            trade_record = {
                                "pair": held_pair,
                                "side": "sell",
                                "price": row["ticker"]["bid"],
                                "volume": sell_volume,
                                "pnl": pnl,
                                "reason": sell_eval["reason"],
                            }
                            learning.record_live_trade(trade_record)
                            sell_decision = {
                                "action": "sell",
                                "pair": held_pair,
                                "reason": sell_eval["reason"],
                                "pnl_pct": sell_eval["pnl_pct"],
                                "pnl": pnl,
                                "order": sell_order,
                            }
                            db.add(Trade(kind="trade", pair=held_pair, side="sell", price=row["ticker"]["bid"], volume=sell_volume, pnl=pnl, payload=json.dumps(trade_record, default=str)))
                            db.add(BotEvent(kind="sell", payload=json.dumps(sell_decision, default=str)))
                        except Exception as exc:
                            print(f"Sell order failed for {held_pair}: {exc}", flush=True)

            # ------------------------------------------------------------------
            # BUY LOGIC
            # ------------------------------------------------------------------
            chosen = strategy.choose(rows, signals, session.mode) if strategy_mode.grid_enabled else {"best": None, "opportunities": []}
            update_signal_watchlist(chosen["opportunities"])
            if strategy_mode.grid_enabled and getattr(x_provider, "provider_name", "") == "future_fun":
                refreshed_signals = await x_provider.latest(active_signal_pairs())
                signals_list = refreshed_signals
                signals = {s.pair: s.model_dump() for s in signals_list}
                chosen = strategy.choose(rows, signals, session.mode)
                update_signal_watchlist(chosen["opportunities"])
            decision = sell_decision or {"action": "wait", "reason": "No opportunity is strong enough yet."}
            if arbitrage_executed:
                decision = {"action": "arbitrage", "reason": arbitrage_decision["reason"], "route": arbitrage_decision.get("route")}
            if strategy_mode.copy_trade_enabled and not sell_decision and copy_trade_candidate:
                ticker = ticker_batch.get(copy_trade_candidate.pair)
                if not ticker:
                    decision = {"action": "wait", "reason": f"Copy trade skipped: {copy_trade_candidate.pair} is not in the active Kraken ticker batch."}
                else:
                    copy_notional = copy_trade_notional(
                        source_notional=copy_trade_candidate.source_notional,
                        scale_pct=settings.copy_trade_scale_pct,
                        max_notional=settings.copy_trade_max_notional_usd,
                        available_cash=live_balance if settings.live_enabled else paper_broker.cash,
                    )
                    candidate_signal = {
                        "provider": "copy_trade",
                        "provider_mock": False,
                        "score": copy_trade_candidate.confidence * 100,
                        "risk_alert": False,
                        "reason": copy_trade_candidate.reason,
                    }
                    regime = next((r["regime"] for r in rows if r["pair"] == copy_trade_candidate.pair), {"label": "sideways"})
                    risk_ok, risk_reason = risk_manager.approve_order(
                        pair=copy_trade_candidate.pair,
                        side="buy",
                        mode=settings.trading_mode,
                        profit_score=max(65, copy_trade_candidate.confidence * 100),
                        x_signal=candidate_signal,
                        regime=regime,
                        session_mode=session.mode,
                        live_order=settings.live_enabled,
                    )
                    if not risk_ok:
                        decision = {"action": "wait", "reason": risk_reason}
                        copy_trade_decision = {"action": "blocked", "reason": risk_reason, "signalCount": len(copy_trade_signals)}
                    elif copy_notional <= 0:
                        decision = {"action": "wait", "reason": "Copy trade skipped: no available cash for the scaled copy size."}
                        copy_trade_decision = {"action": "blocked", "reason": decision["reason"], "signalCount": len(copy_trade_signals)}
                    else:
                        try:
                            broker = live_broker if settings.live_enabled else paper_broker
                            volume = copy_notional / ticker["ask"]
                            copy_reason = copy_trade_candidate.reason or f"Copying {copy_trade_candidate.trader} {copy_trade_candidate.side} signal."
                            order = await broker.place_order(copy_trade_candidate.pair, "buy", "limit", volume, ticker["ask"], copy_reason)
                            if settings.live_enabled:
                                live_positions.record_buy(copy_trade_candidate.pair, volume, ticker["ask"])
                            decision = {"action": "copy_trade", "reason": copy_reason, "order": order}
                            copy_trade_decision = {
                                "action": "copy_trade",
                                "reason": copy_reason,
                                "pair": copy_trade_candidate.pair,
                                "trader": copy_trade_candidate.trader,
                                "notional": copy_notional,
                                "confidence": copy_trade_candidate.confidence,
                                "signalCount": len(copy_trade_signals),
                            }
                            db.add(BotEvent(kind="copy_trade", payload=json.dumps(copy_trade_decision, default=str)))
                        except Exception as exc:
                            decision = {"action": "wait", "reason": f"Copy trade order blocked or failed: {exc}"}
                            copy_trade_decision = {"action": "blocked", "reason": decision["reason"], "signalCount": len(copy_trade_signals)}
            if strategy_mode.grid_enabled and not sell_decision and not arbitrage_executed:  # don't buy in the same loop as a sell or arbitrage execution
                buy_candidates = [o for o in chosen["opportunities"] if o["action"] == "buy"]
                pair_minimums = await live_broker._get_pair_minimums() if settings.live_enabled else {}
                for candidate in buy_candidates:
                    if settings.live_enabled and len(live_positions.all_pairs()) >= settings.max_open_positions:
                        decision = {"action": "wait", "reason": f"Max open positions reached ({settings.max_open_positions}). Waiting for a sell before opening another $1 slice."}
                        break
                    # Skip if we already hold this pair
                    if settings.live_enabled and live_positions.get(candidate["pair"]):
                        continue
                    candidate_signal = signals.get(candidate["pair"], {})
                    if (
                        getattr(x_provider, "provider_name", "") == "future_fun"
                        and not candidate_signal
                        and getattr(x_provider, "last_wallet_count", 0) >= settings.future_fun_min_confirming_wallets
                    ):
                        candidate_signal = {
                            "provider": "future_fun",
                            "provider_mock": False,
                            "score": 55,
                            "risk_alert": False,
                            "reason": "Future.fun wallet metric scan is active, but this pair has no direct position-market edge yet.",
                        }
                    risk_ok, risk_reason = risk_manager.approve_order(pair=candidate["pair"], side="buy", mode=settings.trading_mode, profit_score=candidate["score"], x_signal=candidate_signal, regime=next(r["regime"] for r in rows if r["pair"] == candidate["pair"]), session_mode=session.mode, live_order=settings.live_enabled)
                    if not risk_ok:
                        decision = {"action": "wait", "reason": risk_reason}
                        continue
                    ticker = next(r["ticker"] for r in rows if r["pair"] == candidate["pair"])
                    broker = live_broker if settings.live_enabled else paper_broker
                    sizing_balance = live_balance if settings.live_enabled else settings.paper_starting_balance
                    if settings.live_enabled and settings.portfolio_builder_mode:
                        # Portfolio Builder uses fixed small trade slices so an $8 account
                        # can keep rotating through multiple opportunities instead of one all-in buy.
                        notional = min(settings.live_order_notional_usd, max(0.0, sizing_balance - 0.10))
                        tradable, _, skip_reason = _tradable_notional_for_pair(candidate["pair"], ticker, pair_minimums)
                        if not tradable:
                            decision = {"action": "wait", "reason": skip_reason}
                            continue
                    else:
                        notional = sizing_balance * settings.max_single_order_pct / 100 * candidate["size_multiplier"]
                    if settings.live_enabled and notional <= 0:
                        decision = {"action": "wait", "reason": "No free USD is available for the next fixed trade slice."}
                        break
                    try:
                        buy_volume = notional / ticker["ask"]
                        order = await broker.place_order(candidate["pair"], "buy", "limit", buy_volume, ticker["ask"], candidate["explanation"])
                        if settings.live_enabled:
                            live_positions.record_buy(candidate["pair"], buy_volume, ticker["ask"])
                        decision = {"action": "buy", "reason": candidate["explanation"], "order": order}
                        break  # placed successfully - don't try more pairs
                    except Exception as exc:
                        decision = {"action": "wait", "reason": f"Order blocked or failed: {exc}"}
                        # continue to next candidate
            for s in signals_list:
                db.add(Signal(kind="signal", pair=s.pair, score=s.score, state=s.state, payload=s.model_dump_json()))
            for o in chosen["opportunities"]:
                db.add(Opportunity(kind="opportunity", pair=o["pair"], score=o["score"], action=o["action"], payload=json.dumps(o)))
            db.add(BotEvent(kind="decision", payload=json.dumps(decision, default=str)))
            db.commit()
            snapshot = {
                "appName": settings.app_name,
                "mode": "live" if settings.live_enabled else "paper",
                "strategyMode": strategy_mode.label,
                "botStatus": "running",
                "pairUniverse": {
                    "mode": "all_kraken_usd_spot" if settings.trade_all_kraken_usd_pairs else "configured",
                    "count": len(pair_list),
                    "pairs": pair_list,
                },
                "krakenStatus": "connected" if any(r["ticker"]["source"] == "kraken" for r in rows) else "mock market fallback",
                "emergencyStop": SafetyState.emergency_stop,
                "tickers": [r["ticker"] for r in rows],
                "marketRows": rows,
                "signals": [s.model_dump() for s in signals_list],
                "signalWatchlist": active_signal_pairs(),
                "walletIntelligence": {
                    "provider": getattr(x_provider, "provider_name", "unknown"),
                    "walletCount": getattr(x_provider, "last_wallet_count", 0),
                    "positionCount": getattr(x_provider, "last_position_count", 0),
                    "marketCount": getattr(x_provider, "last_market_count", 0),
                    "pairEdges": getattr(x_provider, "last_pair_edges", {}),
                },
                "opportunities": chosen["opportunities"],
                "arbitrage": {
                    "enabled": settings.arbitrage_enabled,
                    "modeEnabled": strategy_mode.arbitrage_enabled,
                    "executeLive": settings.arbitrage_execute_live,
                    "compoundSizing": settings.arbitrage_compound_sizing,
                    "capitalPct": settings.arbitrage_capital_pct,
                    "maxStartAmount": settings.arbitrage_max_start_amount,
                    "startAsset": settings.arbitrage_start_asset,
                    "startAmount": arbitrage_start_amount,
                    "pairCount": len(arbitrage_pair_list),
                    "opportunities": arbitrage_opportunities,
                    "decision": arbitrage_decision,
                    "cooldownSeconds": settings.arbitrage_cooldown_seconds,
                },
                "copyTrade": {
                    "enabled": strategy_mode.copy_trade_enabled,
                    "source": settings.copy_trade_source,
                    "signalCount": len(copy_trade_signals),
                    "minConfidence": settings.copy_trade_min_confidence,
                    "scalePct": settings.copy_trade_scale_pct,
                    "maxNotionalUsd": settings.copy_trade_max_notional_usd,
                    "candidate": copy_trade_candidate.__dict__ if copy_trade_candidate else None,
                    "decision": copy_trade_decision,
                },
                "decision": decision,
                "session": session.__dict__,
                "account": {"baseCurrency": settings.base_currency, "availableBalance": equity if settings.live_enabled else paper_broker.cash, "usdCash": live_balance if settings.live_enabled else paper_broker.cash, "source": live_balance_reason},
                "riskState": {
                    "dailyLossPct": risk_manager.daily_loss_pct,
                    "sessionLossPct": risk_manager.session_loss_pct,
                    "totalExposurePct": risk_manager.total_exposure_pct,
                    "sessionProtectionActive": session.mode in {"danger_pause", "stopped"},
                },
                "portfolioBuilder": {
                    "strategyMode": strategy_mode.label,
                    "enabled": settings.portfolio_builder_mode,
                    "takeProfitPct": settings.quick_take_profit_pct if settings.portfolio_builder_mode else 1.5,
                    "stopLossPct": settings.quick_stop_loss_pct if settings.portfolio_builder_mode else -1.5,
                    "minHoldSeconds": settings.quick_min_hold_seconds if settings.portfolio_builder_mode else 90,
                    "orderNotionalUsd": settings.live_order_notional_usd,
                    "maxOpenPositions": settings.max_open_positions,
                },
                "livePositions": live_positions.snapshot() if settings.live_enabled else {},
                "positions": paper_broker.positions,
                "orders": paper_broker.orders[-20:],
                "trades": paper_broker.trades[-20:],
                "learning": learning.snapshot(),
            }
            state["snapshot"] = snapshot
            await event_bus.broadcast(snapshot)
        except Exception:
            traceback.print_exc()
        finally:
            db.close()
        await asyncio.sleep(settings.loop_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await configure_pair_universe()
    print(social_feed_startup_message(x_provider.provider_name, x_provider.live_feed), flush=True)
    state["task"] = asyncio.create_task(engine_loop())
    # Start the Playwright X scraper if using the browser-bridge provider
    state["scraper_task"] = None
    if settings.x_provider == "x_browser":
        from app.api.routes_x_bridge import _tweet_buffer as _buf
        attach_buffer(_buf)
        state["scraper_task"] = asyncio.create_task(
            scraper_loop(settings.x_cookies_file, active_signal_pairs)
        )
        print("X Playwright scraper started - will scrape tweets every 5 minutes", flush=True)
    yield
    state["running"] = False
    if state["task"]:
        state["task"].cancel()
    if state["scraper_task"]:
        state["scraper_task"].cancel()
    if hasattr(x_provider, "close"):
        await x_provider.close()
    await kraken_client.close()
    await ccxt_client.close()
    await coinapi_client.close()
    await hummingbot_client.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
import os as _os
_CORS_ORIGINS = [o.strip() for o in _os.environ.get("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_CORS_ORIGINS, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
app.include_router(routes_status.router)
# Mutating routers get the write-token dependency applied to every route
app.include_router(routes_control.router, dependencies=[Depends(require_write_token)])
app.include_router(routes_settings.router)
app.include_router(routes_journal.router)
app.include_router(routes_signals.router)
app.include_router(routes_learning.router)
app.include_router(routes_x_bridge.router)
app.include_router(routes_hummingbot.router, dependencies=[Depends(require_write_token)])
app.include_router(routes_backtest.router, dependencies=[Depends(require_write_token)])
app.include_router(routes_agents.router, dependencies=[Depends(require_write_token)])


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    if not await ws_require_token(websocket):
        return
    queue = await event_bus.connect()
    try:
        if state["snapshot"]:
            await websocket.send_json(state["snapshot"])
        while True:
            await websocket.send_json(await queue.get())
    except WebSocketDisconnect:
        event_bus.disconnect(queue)
