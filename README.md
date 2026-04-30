# Kraken Profit Pilot

Kraken Profit Pilot is a full-stack, beginner-friendly Kraken spot crypto trading bot. It monitors BTC/USD, ETH/USD, and SOL/USD, scores buy-low/sell-high opportunities, starts in Paper Mode, supports guarded live Kraken trading, uses X-style social signals only as confirmation/blocking input, and runs shadow strategies for learning.

Profit is the goal of every session, but profit is never guaranteed. The bot protects capital first. It never uses leverage, futures, martingale sizing, withdrawals, or direct trades from X posts.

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

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

Windows activation:

```powershell
.venv\Scripts\activate
```

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Tests

```bash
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
