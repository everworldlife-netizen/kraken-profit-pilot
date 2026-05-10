# Kraken Profit Pilot

Kraken Profit Pilot is a full-stack, beginner-friendly Kraken spot crypto trading bot. It monitors BTC/USD, ETH/USD, and SOL/USD, scores buy-low/sell-high opportunities, starts in Paper Mode, supports guarded live Kraken trading, uses X-style social signals only as confirmation/blocking input, and runs shadow strategies for learning.

Profit is the goal of every session, but profit is never guaranteed. The bot protects capital first. It never uses leverage, futures, martingale sizing, withdrawals, or direct trades from X posts.

## Continuous Kraken Arbitrage

The backend continuously scans Kraken spot markets for triangular routes such as `USD -> BTC -> ETH -> USD`. The scanner calculates net edge after configured taker fees and a slippage buffer, then publishes the best candidates in the live snapshot.

Strategy selection is controlled by `STRATEGY_MODE`:

```env
STRATEGY_MODE=grid       # grid/profit-score entries and exits only
STRATEGY_MODE=arbitrage  # triangular Kraken arbitrage only
STRATEGY_MODE=hybrid     # run both, with arbitrage execution taking priority in a loop
STRATEGY_MODE=copy_trade # copy configured leader-trade signals only
```

Arbitrage execution is off by default:

```env
ARBITRAGE_ENABLED=true
ARBITRAGE_EXECUTE_LIVE=false
ARBITRAGE_COMPOUND_SIZING=true
ARBITRAGE_CAPITAL_PCT=15.0
ARBITRAGE_MAX_START_AMOUNT=25.0
ARBITRAGE_MIN_PROFIT_PCT=0.75
```

With compounding sizing enabled, the route start amount is recalculated from available cash every loop, capped by `ARBITRAGE_MAX_START_AMOUNT`. To submit real orders, live trading must be enabled and `ARBITRAGE_EXECUTE_LIVE=true` must be set. Before live execution, the bot can verify the candidate against Kraken order-book depth with `ARBITRAGE_DEPTH_VERIFY_LIVE=true`. Live arbitrage orders use IOC limit orders, but Kraken spot does not provide atomic multi-pair triangular execution, so partial fills or rejected follow-up legs can still happen.

## Copy Trade Mode

Copy trade mode reads explicit local copy signals from `COPY_TRADE_SIGNALS_FILE`, or Future.fun wallet-intelligence edges when `COPY_TRADE_SOURCE=future_fun`, and routes any copied entry through normal live-mode, risk, session, spread, and sizing checks.

Example `backend/copy_trade_signals.json`:

```json
{
  "signals": [
    {
      "pair": "BTC/USD",
      "side": "buy",
      "source_notional": 100,
      "confidence": 0.9,
      "trader": "leader-name",
      "reason": "Leader opened a spot BTC position"
    }
  ]
}
```

Sizing uses `source_notional * COPY_TRADE_SCALE_PCT`, capped by `COPY_TRADE_MAX_NOTIONAL_USD` and available USD cash.

Future.fun wallet-intelligence copy mode:

```env
STRATEGY_MODE=copy_trade
X_PROVIDER=future_fun
COPY_TRADE_SOURCE=future_fun
COPY_TRADE_FUTURE_FUN_SOURCE_NOTIONAL=100
COPY_TRADE_MIN_CONFIDENCE=0.75
```

In this mode, the bot scans the active Kraken pair universe, asks the Future.fun provider for wallet confirmations, ignores risky or exit-heavy pairs, and copies only pairs with enough confirming high-quality wallets.

## Reference Sources

The project keeps research repos under `vendor/research` and imports packages where appropriate:

- Hummingbot
- python-kraken-sdk
- Twikit
- twscrape
- TradingView Lightweight Charts
- shadcn/ui
- Tremor
- Recharts
- TanStack Table

Clone commands used/documented:

```bash
mkdir -p vendor/research
git clone https://github.com/hummingbot/hummingbot vendor/research/hummingbot
git clone https://github.com/btschwertfeger/python-kraken-sdk vendor/research/python-kraken-sdk
git clone https://github.com/d60/twikit vendor/research/twikit
git clone https://github.com/vladkens/twscrape vendor/research/twscrape
git clone https://github.com/tradingview/lightweight-charts vendor/research/lightweight-charts
git clone https://github.com/shadcn-ui/ui vendor/research/shadcn-ui
git clone https://github.com/tremorlabs/tremor vendor/research/tremor
git clone https://github.com/recharts/recharts vendor/research/recharts
git clone https://github.com/TanStack/table vendor/research/tanstack-table
```

## Backend Setup

**macOS / Linux (bash)**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

**Windows (PowerShell) — quick start**

Run the convenience script from the repo root to do everything in one step:

```powershell
.\scripts\setup.ps1
```

Or follow the manual steps below.

**Windows (PowerShell) — manual**

> **Note:** PowerShell aliases `curl` to `Invoke-WebRequest`, which does **not** accept Unix flags like `-fsSL`.
> Use `curl.exe` (available natively in Windows 10 1803+ and via Git for Windows) when a command requires those flags, or use the `Invoke-WebRequest` form shown below.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

If you need to download a file from PowerShell instead of using `curl -fsSL <url>`, use one of these equivalents:

```powershell
# Option 1 – curl.exe (ships with Windows 10 1803+ and Git for Windows)
curl.exe -fsSL <url> -o output_file

# Option 2 – Invoke-WebRequest
Invoke-WebRequest -Uri "<url>" -OutFile output_file

# Option 3 – pipe content directly to a command (equivalent of curl url | bash)
$script = (Invoke-WebRequest -Uri "<url>").Content
# review $script before executing it, then:
# Invoke-Expression $script
```

## Frontend Setup

**macOS / Linux / Windows**

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Tests

**macOS / Linux (bash)**

```bash
cd backend
pytest
```

**Windows (PowerShell)**

```powershell
cd backend
pytest
```

## Paper Mode

Paper Mode is the default:

```env
TRADING_MODE=paper
LIVE_TRADING=false
```

Paper Mode runs without Kraken keys and falls back to mock market data if Kraken public endpoints are unavailable.

## Kraken API Safety

Create a Kraken API key with only:

- Query funds
- Query open orders/trades
- Create & modify orders
- Cancel & close orders
- WebSockets access if needed

Warnings:

- Never enable withdrawals.
- Never paste keys into the frontend.
- Store keys only in `backend/.env`.
- Use IP restrictions if Kraken offers them for your account.
- Start with Paper Mode and tiny live order sizes.

## Enable Live Mode Safely

Live trading is implemented through Kraken REST `AddOrder`, `CancelOrder`, `CancelAll`, `Balance`, `OpenOrders`, and `TradesHistory`.

1. Run Paper Mode first.
2. Confirm bot behavior and journal output.
3. Put Kraken keys in `backend/.env`.
4. Set `TRADING_MODE=live`.
5. Set `LIVE_TRADING=true`.
6. Restart the backend.
7. Confirm Live Mode in the UI.
8. Use small size first.

The backend refuses live orders unless both `TRADING_MODE=live` and `LIVE_TRADING=true` are set, emergency stop is false, Kraken keys exist, risk/session/profit/X checks approve, and the market regime is not danger.

## Important Files

- Strategy: `backend/app/strategy/profit_score.py`, `backend/app/strategy/grid_strategy.py`
- Risk: `backend/app/strategy/risk_manager.py`, `backend/app/core/safety.py`
- Kraken live trading: `backend/app/exchange/kraken_rest.py`, `backend/app/brokers/live_broker.py`
- Paper trading: `backend/app/brokers/paper_broker.py`
- X signals: `backend/app/signals/*`
- Learning: `backend/app/learning/*`
- UI: `frontend/app/*`, `frontend/components/*`, `frontend/lib/*`

## Known Limitations

- Public/private REST trading is implemented; WebSocket has architecture in place with REST polling fallback.
- Twikit/twscrape providers use the same provider interface and degrade to mock behavior unless credentials/session setup is added.
- Minimum order sizes are conservative static defaults and should be verified against current Kraken asset-pair metadata before serious live use.
- The bot can lose money. It is not financial advice.

## Exact Next Steps

1. Run backend tests.
2. Start backend in Paper Mode.
3. Start frontend.
4. Watch the Command Center and History pages for paper orders.
5. Add Kraken API keys only to backend `.env`.
6. Test private read endpoints.
7. Enable live mode only after you understand real money can be lost.
