"""Sell decision logic for live positions.

The bot buys low and sells high. This module evaluates whether to exit
a position based on profit target, stop loss, signal quality, and regime.
"""

from app.config import get_settings


# Default thresholds. Portfolio Builder Mode can tighten these via Settings.
DEFAULT_PROFIT_TARGET_PCT = 1.5
DEFAULT_STOP_LOSS_PCT = -1.5
DEFAULT_MIN_HOLD_SECONDS = 90
BEARISH_SCORE_THRESHOLD = 35  # X signal score below this means consider selling.


def _exit_thresholds() -> dict:
    cfg = get_settings()
    if cfg.portfolio_builder_mode:
        return {
            "profit_target_pct": max(0.1, cfg.quick_take_profit_pct),
            "stop_loss_pct": min(-0.1, cfg.quick_stop_loss_pct),
            "min_hold_seconds": max(0, cfg.quick_min_hold_seconds),
            "mode_label": "Portfolio Builder",
        }
    return {
        "profit_target_pct": DEFAULT_PROFIT_TARGET_PCT,
        "stop_loss_pct": DEFAULT_STOP_LOSS_PCT,
        "min_hold_seconds": DEFAULT_MIN_HOLD_SECONDS,
        "mode_label": "Standard",
    }


def evaluate_sell(
    pair: str,
    position: dict,
    current_price: float,
    x_signal: dict,
    regime: dict,
    session_mode: str = "profit_hunt",
) -> dict:
    """Return a sell evaluation for a held position."""
    import time

    avg_cost = position.get("avg_cost", current_price)
    amount = position.get("amount", 0.0)
    buy_time = position.get("buy_time", 0.0)
    hold_seconds = time.time() - buy_time

    thresholds = _exit_thresholds()
    profit_target_pct = thresholds["profit_target_pct"]
    stop_loss_pct = thresholds["stop_loss_pct"]
    min_hold_seconds = thresholds["min_hold_seconds"]
    mode_label = thresholds["mode_label"]

    if avg_cost <= 0 or amount <= 0:
        return {"action": "hold", "reason": "No valid position to evaluate.", "urgency": 0.0, "pnl_pct": 0.0}

    pnl_pct = (current_price - avg_cost) / avg_cost * 100

    # 1. Emergency exit signals.
    if x_signal.get("risk_alert"):
        return {
            "action": "sell",
            "reason": f"X risk alert active - exiting {pair} (P&L {pnl_pct:+.2f}%)",
            "urgency": 1.0,
            "pnl_pct": pnl_pct,
        }

    if regime.get("label") == "danger":
        return {
            "action": "sell",
            "reason": f"Danger regime - protecting capital on {pair} (P&L {pnl_pct:+.2f}%)",
            "urgency": 0.95,
            "pnl_pct": pnl_pct,
        }

    if session_mode == "danger_pause":
        return {
            "action": "sell",
            "reason": f"Session danger pause - liquidating {pair} (P&L {pnl_pct:+.2f}%)",
            "urgency": 0.9,
            "pnl_pct": pnl_pct,
        }

    # Stop-loss protection must not wait for the hold timer in quick-profit mode.
    if pnl_pct <= stop_loss_pct:
        return {
            "action": "sell",
            "reason": f"{mode_label} stop loss hit on {pair}: {pnl_pct:.2f}% <= {stop_loss_pct}%",
            "urgency": 0.9,
            "pnl_pct": pnl_pct,
        }

    # Respect minimum hold time to avoid order race conditions.
    if hold_seconds < min_hold_seconds:
        return {
            "action": "hold",
            "reason": f"Holding {pair} - minimum hold period ({hold_seconds:.0f}s / {min_hold_seconds}s)",
            "urgency": 0.0,
            "pnl_pct": pnl_pct,
        }

    # 2. Profit target.
    if pnl_pct >= profit_target_pct:
        return {
            "action": "sell",
            "reason": f"{mode_label} profit target hit on {pair}: +{pnl_pct:.2f}% >= {profit_target_pct}%",
            "urgency": 0.85,
            "pnl_pct": pnl_pct,
        }

    # Tighten target in lock_gains session mode.
    if session_mode == "lock_gains" and pnl_pct >= profit_target_pct * 0.5:
        return {
            "action": "sell",
            "reason": f"Lock-gains mode: taking early profit on {pair} at +{pnl_pct:.2f}%",
            "urgency": 0.75,
            "pnl_pct": pnl_pct,
        }

    # 3. Signal reversal. Only trust live signals, not mock.
    if not x_signal.get("provider_mock", True):
        x_score = x_signal.get("score", 50)
        if x_score < BEARISH_SCORE_THRESHOLD:
            return {
                "action": "sell",
                "reason": f"Bearish X signal on {pair}: score={x_score:.0f} < {BEARISH_SCORE_THRESHOLD} (P&L {pnl_pct:+.2f}%)",
                "urgency": 0.7,
                "pnl_pct": pnl_pct,
            }

    # 4. Downtrend regime with negative P&L.
    if regime.get("label") == "downtrend" and pnl_pct < -0.5:
        return {
            "action": "sell",
            "reason": f"Downtrend + losing position on {pair}: {pnl_pct:.2f}%",
            "urgency": 0.6,
            "pnl_pct": pnl_pct,
        }

    return {
        "action": "hold",
        "reason": f"Holding {pair} - P&L {pnl_pct:+.2f}%, no exit signal",
        "urgency": 0.0,
        "pnl_pct": pnl_pct,
    }
