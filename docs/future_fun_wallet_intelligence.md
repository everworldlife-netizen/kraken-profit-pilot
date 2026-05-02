# Future.fun Wallet Intelligence

Kraken Profit Pilot uses Future.fun as an intelligence layer, not as an automatic blind copy button.

## Best Future.fun Resources

1. Trader leaderboard
   - URL: `https://app.future.fun/scouter/infinite?node=root.traders`
   - Purpose: find high-quality wallets.
   - Metrics used: Future.fun score, PnL, win rate, wins/losses, trade count, volume, Sharpe, and profit factor.
   - Bot effect: confirms that strong wallets are worth listening to before a Kraken trade is allowed.

2. Position feed
   - URL: `https://app.future.fun/scouter/infinite?node=root.positions`
   - Purpose: true copy-trade direction when rows are available.
   - Metrics used: wallet, side/action, asset mention, and position context.
   - Bot effect: buy/hold activity can confirm a technical buy; sell/risk activity can reduce or block it.

3. Market intelligence
   - URL: `https://app.future.fun/scouter/infinite?node=root.markets`
   - Purpose: crypto narrative and odds context.
   - Metrics used: market title, yes/no probability, volume, and expiry.
   - Bot effect: crypto-specific markets can add bullish, bearish, or risk context for matching Kraken pairs.

## Trading Rules

- Future.fun does not force trades by itself.
- Kraken price action still decides the buy-low/sell-high setup.
- Future.fun wallet metrics confirm whether the setup is worth considering.
- Future.fun position-feed exits and risk terms can block buys or protect positions.
- Wallet leaderboard quality can confirm broad market participation when direct pair activity is not available.
- No profit is guaranteed.

## Local Data Files

- `backend/future_fun_wallets.json`: exported trader leaderboard rows.
- `backend/future_fun_positions.json`: exported position feed rows when available.
- `backend/future_fun_markets.json`: exported market intelligence rows.

These files are gitignored because they are account/session-derived trading intelligence.

## Current Limitation

Future.fun blocks direct backend scraping in some logged-out or non-browser contexts. The current reliable workflow is to use the logged-in in-app browser to export visible Future.fun data into the local JSON files, then the backend consumes those files every loop.
