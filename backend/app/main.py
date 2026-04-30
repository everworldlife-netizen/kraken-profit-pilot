import asyncio
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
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
from app.signals.sentiment import social_feed_startup_message
from app.strategy.grid_strategy import GridStrategy
from app.strategy.risk_manager import RiskManager
from app.strategy.session_manager import SessionManager
from app.brokers.paper_broker import PaperBroker
from app.brokers.live_broker import LiveBroker
from app.learning.learning_engine import LearningEngine
from app.models.db_models import Tick, Signal, Opportunity, BotEvent
from app.api import routes_status, routes_control, routes_settings, routes_journal, routes_signals, routes_learning, routes_x_bridge
from app import runtime


settings = get_settings()
state = runtime.state
market = MockMarket()
store = MarketStore()


def build_x_provider():
    cfg = get_settings()
    if cfg.x_provider == "x_browser":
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
learning = LearningEngine()
runtime.learning_engine = learning
strategy = GridStrategy()


def _base_currency_keys(base_currency: str) -> list[str]:
    currency = base_currency.upper()
    aliases = {
        "USD": ["ZUSD", "USD"],
        "EUR": ["ZEUR", "EUR"],
        "GBP": ["ZGBP", "GBP"],
        "CAD": ["ZCAD", "CAD"],
    }
    return aliases.get(currency, [currency])


async def get_live_base_balance() -> tuple[float, str]:
    try:
        balances = await live_broker.fetch_balances()
    except Exception as exc:
        return 0.0, f"Live balance unavailable: {exc}"
    total = 0.0
    for key in _base_currency_keys(settings.base_currency):
        try:
            total += float(balances.get(key, 0) or 0)
        except (TypeError, ValueError):
            continue
    return total, "Kraken base-currency balance"


async def engine_loop() -> None:
    state["running"] = True
    while state["running"]:
        db = SessionLocal()
        try:
            prices, rows = {}, []
            live_balance = settings.paper_starting_balance
            live_balance_reason = "Paper starting balance"
            if settings.live_enabled:
                live_balance, live_balance_reason = await get_live_base_balance()
                if session_manager.state.start_equity == settings.paper_starting_balance:
                    session_manager.state.start_equity = live_balance
            signals_list = await x_provider.latest(settings.pair_list)
            if not signals_list and x_provider.provider_name != "mock":
                signals_list = await MockXProvider().latest(settings.pair_list)
            signals = {s.pair: s.model_dump() for s in signals_list}
            for pair in settings.pair_list:
                try:
                    ticker = await kraken_client.get_ticker(pair)
                except Exception:
                    ticker = market.ticker(pair)
                prices[pair] = ticker["last"]
                indicators = store.add(pair, ticker["last"])
                regime = detect_regime(indicators, ticker["spread_pct"])
                rows.append({"pair": pair, "ticker": ticker, "indicators": indicators, "regime": regime})
                db.add(Tick(kind="tick", pair=pair, price=ticker["last"], payload=json.dumps({"ticker": ticker, "indicators": indicators, "regime": regime})))
            equity = paper_broker.equity(prices) if not settings.live_enabled else live_balance
            session = session_manager.update(equity)
            chosen = strategy.choose(rows, signals, session.mode)
            best = chosen["best"]
            decision = {"action": "wait", "reason": "No opportunity is strong enough yet."}
            if best and best["action"] == "buy":
                risk_ok, risk_reason = risk_manager.approve_order(pair=best["pair"], side="buy", mode=settings.trading_mode, profit_score=best["score"], x_signal=signals.get(best["pair"], {}), regime=next(r["regime"] for r in rows if r["pair"] == best["pair"]), session_mode=session.mode, live_order=settings.live_enabled)
                if risk_ok:
                    ticker = next(r["ticker"] for r in rows if r["pair"] == best["pair"])
                    broker = live_broker if settings.live_enabled else paper_broker
                    sizing_balance = live_balance if settings.live_enabled else settings.paper_starting_balance
                    notional = sizing_balance * settings.max_single_order_pct / 100 * best["size_multiplier"]
                    try:
                        if settings.live_enabled and notional < 5.0:
                            raise ValueError(f"Live order blocked: calculated notional ${notional:.2f} is below the $5.00 safety floor from {live_balance_reason}.")
                        order = await broker.place_order(best["pair"], "buy", "limit", notional / ticker["ask"], ticker["ask"], best["explanation"])
                        decision = {"action": "buy", "reason": best["explanation"], "order": order}
                    except Exception as exc:
                        decision = {"action": "wait", "reason": f"Order blocked or failed: {exc}"}
                else:
                    decision = {"action": "wait", "reason": risk_reason}
            for s in signals_list:
                db.add(Signal(kind="signal", pair=s.pair, score=s.score, state=s.state, payload=s.model_dump_json()))
            for o in chosen["opportunities"]:
                db.add(Opportunity(kind="opportunity", pair=o["pair"], score=o["score"], action=o["action"], payload=json.dumps(o)))
            db.add(BotEvent(kind="decision", payload=json.dumps(decision, default=str)))
            db.commit()
            snapshot = {
                "appName": settings.app_name,
                "mode": "live" if settings.live_enabled else "paper",
                "botStatus": "running",
                "krakenStatus": "connected" if any(r["ticker"]["source"] == "kraken" for r in rows) else "mock market fallback",
                "emergencyStop": SafetyState.emergency_stop,
                "tickers": [r["ticker"] for r in rows],
                "marketRows": rows,
                "signals": [s.model_dump() for s in signals_list],
                "opportunities": chosen["opportunities"],
                "decision": decision,
                "session": session.__dict__,
                "account": {"baseCurrency": settings.base_currency, "availableBalance": live_balance if settings.live_enabled else paper_broker.cash, "source": live_balance_reason},
                "riskState": {"dailyLossPct": risk_manager.daily_loss_pct, "sessionLossPct": risk_manager.session_loss_pct, "totalExposurePct": risk_manager.total_exposure_pct},
                "positions": paper_broker.positions,
                "orders": paper_broker.orders[-20:],
                "trades": paper_broker.trades[-20:],
                "learning": learning.snapshot(),
            }
            state["snapshot"] = snapshot
            await event_bus.broadcast(snapshot)
        finally:
            db.close()
        await asyncio.sleep(settings.loop_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    print(social_feed_startup_message(x_provider.provider_name, x_provider.live_feed), flush=True)
    state["task"] = asyncio.create_task(engine_loop())
    yield
    state["running"] = False
    if state["task"]:
        state["task"].cancel()
    await kraken_client.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(routes_status.router)
app.include_router(routes_control.router)
app.include_router(routes_settings.router)
app.include_router(routes_journal.router)
app.include_router(routes_signals.router)
app.include_router(routes_learning.router)
app.include_router(routes_x_bridge.router)


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    queue = await event_bus.connect()
    try:
        if state["snapshot"]:
            await websocket.send_json(state["snapshot"])
        while True:
            await websocket.send_json(await queue.get())
    except WebSocketDisconnect:
        event_bus.disconnect(queue)
