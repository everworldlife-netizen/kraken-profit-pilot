"""
GET /api/kraken/positions

Fetches the full Kraken account position analysis: balances, cost basis
from trade history, current prices, unrealized P&L, and open orders.
Works in both live and paper modes; paper mode returns a snapshot of the
paper broker's simulated positions.
"""

import time
from fastapi import APIRouter
from app.config import get_settings
from app.exchange.kraken_rest import KrakenApiError

router = APIRouter(prefix="/api/kraken", tags=["positions"])


def _friendly_asset(asset: str) -> str:
    normalized = asset.upper().strip()
    aliases = {
        "XBT": "BTC", "XXBT": "BTC",
        "XETH": "ETH", "XETH": "ETH",
        "ZUSD": "USD", "ZEUR": "EUR",
        "ZGBP": "GBP", "ZCAD": "CAD",
        "ZAUD": "AUD", "ZJPY": "JPY",
    }
    if normalized in aliases:
        return aliases[normalized]
    if len(normalized) > 3 and normalized.startswith("X"):
        return normalized[1:]
    return normalized


def _is_stablecoin_or_fiat(asset: str) -> bool:
    return asset.upper() in {"USD", "USDT", "USDC", "EUR", "GBP", "CAD", "AUD", "JPY", "DAI", "BUSD", "TUSD"}


@router.get("/positions")
async def kraken_positions():
    """
    Analyze all current Kraken positions:
    - Non-zero asset balances
    - Cost basis computed from trade history
    - Current price fetched live
    - Unrealized P&L per position and overall
    - Open orders summary
    """
    from app.main import kraken_client

    settings = get_settings()
    result: dict = {
        "connected": False,
        "liveMode": settings.live_enabled,
        "timestamp": int(time.time()),
        "error": None,
        "account": {},
        "positions": [],
        "openOrders": [],
        "summary": {},
    }

    # --- 1. Fetch balances ---
    try:
        balances = await kraken_client.get_balance()
        result["connected"] = True
    except KrakenApiError as exc:
        result["error"] = f"Kraken API error: {exc}"
        return result
    except Exception as exc:
        result["error"] = f"Connection error: {exc}"
        return result

    # Filter to non-dust balances (≥ 0.000001)
    held = {
        _friendly_asset(asset): float(amount)
        for asset, amount in balances.items()
        if float(amount or 0) >= 1e-6
    }

    # --- 2. Build cost basis from full trade history (paginated) ---
    # cost_basis[asset] = (total_cost_usd, total_volume)
    cost_basis: dict[str, tuple[float, float]] = {}
    try:
        history = await kraken_client.get_all_trades()
        trades_raw = history.get("trades", {})
        for trade in trades_raw.values():
            pair_code = trade.get("pair", "")
            # Determine base asset from pair code
            # Kraken pair codes look like XXBTZUSD, XETHZUSD, SOLUSD, etc.
            asset = _resolve_base_asset(pair_code)
            if not asset:
                continue
            vol = float(trade.get("vol", 0))
            cost = float(trade.get("cost", 0))
            side = trade.get("type", "")
            if side == "buy":
                prev_cost, prev_vol = cost_basis.get(asset, (0.0, 0.0))
                cost_basis[asset] = (prev_cost + cost, prev_vol + vol)
            elif side == "sell":
                # Reduce cost basis on sells (FIFO approximation)
                prev_cost, prev_vol = cost_basis.get(asset, (0.0, 0.0))
                if prev_vol > 0:
                    avg = prev_cost / prev_vol
                    new_vol = max(0.0, prev_vol - vol)
                    cost_basis[asset] = (avg * new_vol, new_vol)
    except Exception:
        pass  # cost basis will fall back to None

    # --- 3. Get current prices for all crypto holdings ---
    crypto_assets = [a for a in held if not _is_stablecoin_or_fiat(a)]
    pair_map = {asset: f"{asset}/USD" for asset in crypto_assets}
    prices: dict[str, float] = {}
    if pair_map:
        try:
            tickers = await kraken_client.get_tickers(list(pair_map.values()))
            for asset, pair in pair_map.items():
                if pair in tickers:
                    prices[asset] = tickers[pair]["last"]
        except Exception:
            # Try one by one as fallback
            for asset, pair in pair_map.items():
                try:
                    t = await kraken_client.get_ticker(pair)
                    prices[asset] = t["last"]
                except Exception:
                    pass

    # --- 4. Build positions list ---
    positions = []
    total_value_usd = 0.0
    total_cost_usd = 0.0
    total_unrealized_pnl = 0.0

    for asset, amount in held.items():
        if _is_stablecoin_or_fiat(asset):
            pos = {
                "asset": asset,
                "amount": amount,
                "valueUsd": amount,
                "currentPrice": 1.0,
                "avgCost": 1.0,
                "costBasisUsd": amount,
                "unrealizedPnl": 0.0,
                "unrealizedPnlPct": 0.0,
                "isFiat": True,
            }
            total_value_usd += amount
            total_cost_usd += amount
        else:
            price = prices.get(asset)
            value_usd = amount * price if price else None
            cb_cost, cb_vol = cost_basis.get(asset, (0.0, 0.0))
            if cb_vol > 0 and cb_cost > 0:
                avg_cost = cb_cost / cb_vol
                cost_basis_usd = avg_cost * amount
            else:
                avg_cost = None
                cost_basis_usd = None

            if value_usd is not None and cost_basis_usd is not None:
                unrealized_pnl = value_usd - cost_basis_usd
                unrealized_pnl_pct = ((value_usd / cost_basis_usd) - 1) * 100 if cost_basis_usd else None
            else:
                unrealized_pnl = None
                unrealized_pnl_pct = None

            if value_usd is not None:
                total_value_usd += value_usd
            if cost_basis_usd is not None:
                total_cost_usd += cost_basis_usd
            if unrealized_pnl is not None:
                total_unrealized_pnl += unrealized_pnl

            pos = {
                "asset": asset,
                "amount": amount,
                "valueUsd": value_usd,
                "currentPrice": price,
                "avgCost": avg_cost,
                "costBasisUsd": cost_basis_usd,
                "unrealizedPnl": unrealized_pnl,
                "unrealizedPnlPct": unrealized_pnl_pct,
                "isFiat": False,
            }
        positions.append(pos)

    # Sort: crypto first (by value desc), then fiat
    positions.sort(key=lambda p: (p["isFiat"], -(p["valueUsd"] or 0)))

    # Recompute totals only over positions where we have both sides
    costed_value = sum(p["valueUsd"] for p in positions if p["costBasisUsd"] is not None and p["valueUsd"] is not None)
    costed_basis = sum(p["costBasisUsd"] for p in positions if p["costBasisUsd"] is not None)
    costed_pnl = costed_value - costed_basis if costed_basis > 0 else None
    costed_pnl_pct = ((costed_value / costed_basis) - 1) * 100 if costed_basis > 0 else None
    positions_with_cost = sum(1 for p in positions if p["costBasisUsd"] is not None and not p["isFiat"])
    positions_without_cost = sum(1 for p in positions if p["costBasisUsd"] is None and not p["isFiat"])

    # --- 5. Open orders ---
    open_orders_summary = []
    try:
        orders_raw = await kraken_client.get_open_orders()
        for txid, order in orders_raw.get("open", {}).items():
            descr = order.get("descr", {})
            vol = float(order.get("vol", 0))
            vol_exec = float(order.get("vol_exec", 0))
            open_orders_summary.append({
                "txid": txid,
                "pair": descr.get("pair", ""),
                "side": descr.get("type", ""),
                "orderType": descr.get("ordertype", ""),
                "price": float(descr.get("price", 0) or 0),
                "volume": vol,
                "volumeExecuted": vol_exec,
                "volumeRemaining": vol - vol_exec,
                "status": order.get("status", ""),
                "openedAt": order.get("opentm"),
            })
    except Exception:
        pass

    # --- 6. Account summary ---
    usd_cash = held.get("USD", 0.0)
    for stablecoin in ("USDT", "USDC"):
        usd_cash += held.get(stablecoin, 0.0)

    total_unrealized_pnl_pct = (
        ((total_value_usd / total_cost_usd) - 1) * 100
        if total_cost_usd > 0 else None
    )

    result["account"] = {
        "usdCash": held.get("USD", 0.0),
        "totalValueUsd": total_value_usd,
        "totalCostBasisUsd": costed_basis if costed_basis > 0 else None,
        "totalUnrealizedPnl": costed_pnl,
        "totalUnrealizedPnlPct": costed_pnl_pct,
        "positionsWithCostBasis": positions_with_cost,
        "positionsWithoutCostBasis": positions_without_cost,
        "openOrderCount": len(open_orders_summary),
    }
    result["positions"] = positions
    result["openOrders"] = open_orders_summary
    result["summary"] = {
        "positionCount": len([p for p in positions if not p["isFiat"]]),
        "totalAssets": len(positions),
        "hasApiKeys": bool(settings.kraken_api_key and settings.kraken_api_secret),
    }
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PAIR_PREFIX_MAP = {
    "XXBT": "BTC", "XBT": "BTC",
    "XETH": "ETH",
    "XLTC": "LTC",
    "XXRP": "XRP",
    "XXLM": "XLM",
    "XZEC": "ZEC",
    "XXMR": "XMR",
    "XREP": "REP",
    "XDAO": "DAO",
}

_QUOTE_SUFFIXES = {"ZUSD", "ZEUR", "ZGBP", "ZCAD", "ZAUD", "USD", "EUR", "GBP", "CAD", "AUD", "JPY", "USDT", "USDC"}


def _resolve_base_asset(pair_code: str) -> str | None:
    """Extract base asset name (friendly) from a Kraken pair code like XXBTZUSD."""
    code = pair_code.upper()
    # Try known Kraken prefixes first
    for prefix, asset in _PAIR_PREFIX_MAP.items():
        if code.startswith(prefix):
            return asset
    # Strip known quote suffixes from the end
    for suffix in sorted(_QUOTE_SUFFIXES, key=len, reverse=True):
        if code.endswith(suffix):
            base = code[: -len(suffix)]
            if base:
                return _friendly_asset(base)
    # wsname style: "BTC/USD"
    if "/" in pair_code:
        base = pair_code.split("/")[0]
        return _friendly_asset(base)
    return None
