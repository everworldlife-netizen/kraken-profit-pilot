"""
Rule-based Trading Agent — receives TradingRecommendation objects and executes
orders via the broker. No LLM API required.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from app.agents.research_agent import TradingRecommendation

log = logging.getLogger(__name__)

MAX_DEPLOYED_PCT = 60.0
MIN_CONFIDENCE = 0.65
MIN_ORDER_USD = 1.0


class TradingAgent:
    """
    Evaluates recommendations against risk limits and executes orders.
    Works in paper mode (simulated) or live mode (real Kraken orders).
    """

    def __init__(
        self,
        api_key: str = "",  # unused, kept for interface compatibility
        broker: Any = None,
        market_client: Any = None,
        paper_mode: bool = True,
    ):
        self._broker = broker
        self._market_client = market_client
        self._paper_mode = paper_mode
        self._execution_log: list[dict] = []

    async def _get_balance(self) -> dict:
        try:
            if self._broker:
                return await self._broker.fetch_balances()
        except Exception as e:
            log.warning("fetch_balances failed: %s", e)
        return {}

    async def _get_price(self, pair: str) -> float:
        try:
            if self._market_client:
                tickers = await self._market_client.get_tickers([pair])
                t = tickers.get(pair, {})
                return float(t.get("last", t.get("close", 0)) or 0)
        except Exception as e:
            log.warning("get_price %s failed: %s", pair, e)
        return 0.0

    def _calc_usd_balance(self, balances: dict) -> float:
        usd = float(balances.get("USD", balances.get("ZUSD", 0)) or 0)
        # PaperBroker stores balance differently
        if isinstance(balances, dict) and "balance" in balances:
            usd = float(balances["balance"])
        return usd

    async def execute(self, recommendation: TradingRecommendation) -> dict:
        result: dict = {
            "executed": False,
            "pair": recommendation.pair,
            "action": recommendation.action,
            "recommendation": recommendation.to_dict(),
            "timestamp": time.time(),
        }

        if not recommendation.is_actionable():
            result["reason"] = f"Skipped: action={recommendation.action} confidence={recommendation.confidence:.2f} (min {MIN_CONFIDENCE})"
            log.info("Trading Agent: %s", result["reason"])
            self._execution_log.append(result)
            return result

        if self._broker is None:
            result["reason"] = "No broker available"
            self._execution_log.append(result)
            return result

        balances = await self._get_balance()
        usd_balance = self._calc_usd_balance(balances)

        if usd_balance < MIN_ORDER_USD:
            result["reason"] = f"Insufficient balance: ${usd_balance:.2f}"
            log.warning("Trading Agent: %s", result["reason"])
            self._execution_log.append(result)
            return result

        price = recommendation.entry_price or await self._get_price(recommendation.pair)
        if price <= 0:
            result["reason"] = "Could not determine entry price"
            self._execution_log.append(result)
            return result

        size_usd = usd_balance * (recommendation.position_size_pct / 100)
        size_usd = max(min(size_usd, usd_balance * (MAX_DEPLOYED_PCT / 100)), MIN_ORDER_USD)
        volume = size_usd / price

        try:
            if recommendation.action == "buy":
                if self._paper_mode:
                    order = {
                        "paper": True,
                        "order_id": f"paper-{int(time.time())}",
                        "pair": recommendation.pair,
                        "side": "buy",
                        "volume": volume,
                        "price": price,
                    }
                    log.info("[PAPER] Buy %s %.6f @ %.4f (~$%.2f)", recommendation.pair, volume, price, size_usd)
                else:
                    order = await self._broker.place_limit_buy(
                        pair=recommendation.pair,
                        volume=volume,
                        price=price,
                        reason=f"agent: {recommendation.reasoning[:60]}",
                    )
            else:  # sell
                if self._paper_mode:
                    order = {
                        "paper": True,
                        "order_id": f"paper-{int(time.time())}",
                        "pair": recommendation.pair,
                        "side": "sell",
                        "volume": volume,
                        "price": price,
                    }
                    log.info("[PAPER] Sell %s %.6f @ %.4f (~$%.2f)", recommendation.pair, volume, price, size_usd)
                else:
                    order = await self._broker.place_limit_sell(
                        pair=recommendation.pair,
                        volume=volume,
                        price=price,
                        reason=f"agent: {recommendation.reasoning[:60]}",
                    )

            result.update({
                "executed": True,
                "order_id": order.get("order_id") or order.get("txid"),
                "size_usd": round(size_usd, 2),
                "price": price,
                "volume": volume,
                "reason": recommendation.reasoning,
                "paper": self._paper_mode,
            })

        except Exception as e:
            result["reason"] = f"Order failed: {e}"
            log.error("Trading Agent order error: %s", e)

        self._execution_log.append(result)
        if len(self._execution_log) > 100:
            self._execution_log.pop(0)

        log.info(
            "Trading Agent: executed=%s %s %s @ %.4f",
            result["executed"], recommendation.action, recommendation.pair, price,
        )
        return result

    def get_execution_log(self) -> list[dict]:
        return list(reversed(self._execution_log))
