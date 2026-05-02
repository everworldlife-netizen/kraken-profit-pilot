"""Future.fun wallet-intelligence signal provider.

When X_PROVIDER=future_fun, this is the only non-price signal source. It ranks
wallets by Future.fun metrics, extracts what strong wallets are buying, holding,
or selling, and turns that into directional pair signals for the trading bot.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.models.schemas import XSignal
from app.signals.x_provider_base import XProviderBase


BUY_WORDS = {"buy", "bought", "long", "open", "opened", "opening", "increase", "increased", "adding", "new", "holding", "hold", "position"}
SELL_WORDS = {"sell", "sold", "short", "close", "closed", "closing", "decrease", "decreased", "scale out", "scaling out", "exit", "exited"}
RISK_WORDS = {"rug", "scam", "exploit", "liquidated", "suspended", "loss_streak", "loss streak"}
ASSET_ALIASES = {
    "BTC": {"BTC", "BITCOIN", "XBT"},
    "ETH": {"ETH", "ETHEREUM"},
    "SOL": {"SOL", "SOLANA"},
    "XRP": {"XRP", "RIPPLE"},
    "DOGE": {"DOGE", "DOGECOIN"},
    "AVAX": {"AVAX", "AVALANCHE"},
    "LINK": {"LINK", "CHAINLINK"},
}


class FutureFunProvider(XProviderBase):
    provider_name = "future_fun"
    live_feed = True

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._cache: tuple[float, list[dict[str, Any]]] = (0.0, [])
        self._positions_cache: tuple[float, list[dict[str, Any]]] = (0.0, [])
        self._markets_cache: tuple[float, list[dict[str, Any]]] = (0.0, [])
        self._client = httpx.AsyncClient(timeout=20)
        self.last_wallet_count = 0
        self.last_position_count = 0
        self.last_market_count = 0
        self.last_pair_edges: dict[str, dict[str, Any]] = {}

    async def latest(self, pairs: list[str]) -> list[XSignal]:
        wallets = await self._wallet_rows()
        positions = await self._position_rows()
        markets = await self._market_rows()
        self.last_pair_edges = {pair: self._pair_edge(pair, wallets, positions, markets) for pair in pairs}
        return [self._edge_to_signal(pair, edge) for pair, edge in self.last_pair_edges.items()]

    async def close(self) -> None:
        await self._client.aclose()

    async def _wallet_rows(self) -> list[dict[str, Any]]:
        ts, rows = self._cache
        if time.monotonic() - ts < 120:
            return rows

        payload: Any = None
        if self.settings.future_fun_wallets_file:
            path = Path(self.settings.future_fun_wallets_file)
            if path.exists():
                payload = json.loads(path.read_text(encoding="utf-8"))

        if payload is None and self.settings.future_fun_wallets_url:
            response = await self._client.get(self.settings.future_fun_wallets_url)
            response.raise_for_status()
            payload = response.json()

        if payload is None and self.settings.future_fun_url:
            payload = await self._fetch_future_fun_payload()

        rows = self._extract_wallets(payload) if payload is not None else []
        rows = sorted(rows, key=self._wallet_score, reverse=True)
        self.last_wallet_count = len(rows)
        self._cache = (time.monotonic(), rows[:250])
        return self._cache[1]

    async def _position_rows(self) -> list[dict[str, Any]]:
        ts, rows = self._positions_cache
        if time.monotonic() - ts < 60:
            return rows
        payload = self._load_json_file(self.settings.future_fun_positions_file)
        rows = self._extract_list(payload, "positions")
        self.last_position_count = len(rows)
        self._positions_cache = (time.monotonic(), rows[:500])
        return self._positions_cache[1]

    async def _market_rows(self) -> list[dict[str, Any]]:
        ts, rows = self._markets_cache
        if time.monotonic() - ts < 300:
            return rows
        payload = self._load_json_file(self.settings.future_fun_markets_file)
        rows = self._extract_list(payload, "markets")
        self.last_market_count = len(rows)
        self._markets_cache = (time.monotonic(), rows[:500])
        return self._markets_cache[1]

    def _load_json_file(self, file_path: str) -> Any:
        if not file_path:
            return None
        path = Path(file_path)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _extract_list(self, payload: Any, key: str) -> list[dict[str, Any]]:
        if payload is None:
            return []
        if isinstance(payload, dict) and isinstance(payload.get(key), list):
            return [item for item in payload[key] if isinstance(item, dict)]
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return []

    async def _fetch_future_fun_payload(self) -> Any:
        headers = {
            "accept": "application/json,text/html;q=0.9,*/*;q=0.8",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/136 Safari/537.36",
        }
        cookies = self._load_cookie_header()
        if cookies:
            headers["cookie"] = cookies
        response = await self._client.get(self.settings.future_fun_url, headers=headers)
        if response.status_code == 403:
            return None
        response.raise_for_status()
        text = response.text.strip()
        if not text:
            return None
        try:
            return response.json()
        except ValueError:
            return self._extract_json_from_html(text)

    def _load_cookie_header(self) -> str:
        path = Path(self.settings.future_fun_cookies_file)
        if not path.exists():
            return ""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return ""
        if isinstance(raw, dict):
            return "; ".join(f"{key}={value}" for key, value in raw.items())
        if isinstance(raw, list):
            return "; ".join(
                f"{item['name']}={item['value']}"
                for item in raw
                if isinstance(item, dict) and item.get("name") and item.get("value")
            )
        return ""

    def _extract_json_from_html(self, html: str) -> Any:
        for marker in ['<script id="__NEXT_DATA__" type="application/json">', '<script id="__NEXT_DATA__">']:
            if marker in html:
                start = html.find(marker) + len(marker)
                end = html.find("</script>", start)
                if end > start:
                    try:
                        return json.loads(html[start:end])
                    except ValueError:
                        pass
        return {"text": html}

    def _extract_wallets(self, payload: Any) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []

        def visit(node: Any) -> None:
            if isinstance(node, dict):
                keys = {str(k).lower() for k in node.keys()}
                has_wallet = {"address", "wallet", "walletaddress", "account", "trader"} & keys
                has_metrics = {"pnl", "profit", "profitloss", "winrate", "win_rate", "trades", "tradecount", "positions"} & keys
                if has_wallet and has_metrics:
                    rows.append(node)
                for value in node.values():
                    visit(value)
            elif isinstance(node, list):
                for item in node:
                    visit(item)

        visit(payload)
        return rows

    def _wallet_metric_only_signal(self, pair: str, wallets: list[dict[str, Any]]) -> XSignal:
        strong = [wallet for wallet in wallets if self._wallet_score(wallet) >= self.settings.future_fun_min_wallet_score]
        if len(strong) < self.settings.future_fun_min_confirming_wallets or not self.settings.future_fun_allow_wallet_quality_confirmation:
            return XSignal(
                pair=pair,
                score=50,
                state="neutral",
                risk_alert=False,
                reason=f"Future.fun scanned {len(wallets)} wallet(s), but only {len(strong)} meet the quality threshold.",
                provider=self.provider_name,
                provider_mock=True,
            )
        top = strong[:10]
        avg = sum(self._wallet_score(wallet) for wallet in top) / len(top)
        score = max(55, min(62, avg * 0.65))
        return XSignal(
            pair=pair,
            score=score,
            state="neutral",
            risk_alert=False,
            reason=f"Future.fun wallet quality confirms market participation: {len(strong)} top wallet(s) scanned; waiting for pair-specific position or market direction.",
            provider=self.provider_name,
            provider_mock=False,
        )

    def _wallet_score(self, wallet: dict[str, Any]) -> float:
        listed_score = self._number(wallet, ["score", "rankScore", "futureScore"], 0.0)
        win_rate = self._number(wallet, ["win_rate", "winRate", "winrate"], 50.0)
        if win_rate <= 1:
            win_rate *= 100
        pnl = self._number(wallet, ["pnl", "profit", "profitLoss", "totalPnl"], 0.0)
        roi = self._number(wallet, ["roi", "return", "returnPct"], 0.0)
        trades = self._number(wallet, ["trades", "trade_count", "tradeCount", "totalTrades"], 0.0)
        volume = self._number(wallet, ["volume", "notional", "totalVolume"], 0.0)
        pnl_score = 50 + max(-30, min(30, pnl / 100))
        roi_score = 50 + max(-25, min(25, roi if abs(roi) <= 100 else roi / 10))
        trade_score = min(100, trades * 2)
        volume_score = min(100, volume / 1000)
        derived = max(0, min(100, win_rate * 0.35 + pnl_score * 0.25 + roi_score * 0.20 + trade_score * 0.12 + volume_score * 0.08))
        if listed_score:
            return max(0, min(100, listed_score * 0.55 + derived * 0.45))
        return derived

    def _pair_edge(self, pair: str, wallets: list[dict[str, Any]], positions: list[dict[str, Any]], markets: list[dict[str, Any]]) -> dict[str, Any]:
        base = pair.split("/", 1)[0].upper()
        confirmations: list[dict[str, Any]] = []
        exits: list[dict[str, Any]] = []
        risks: list[dict[str, Any]] = []
        market_context = self._market_context(base, markets)

        for wallet in wallets:
            score = self._wallet_score(wallet)
            if score < self.settings.future_fun_min_wallet_score:
                continue
            direction = self._wallet_direction_for_base(wallet, base)
            if direction == "buy":
                confirmations.append({"wallet": self._wallet_id(wallet), "score": score})
            elif direction == "sell":
                exits.append({"wallet": self._wallet_id(wallet), "score": score})
            if direction == "risk" or self._wallet_risk(wallet):
                risks.append({"wallet": self._wallet_id(wallet), "score": score})

        quality_wallets = {
            self._wallet_id(wallet): self._wallet_score(wallet)
            for wallet in wallets
            if self._wallet_score(wallet) >= self.settings.future_fun_min_wallet_score
        }
        for position in positions:
            direction = self._position_direction_for_base(position, base)
            if direction == "none":
                continue
            wallet_id = self._wallet_id(position)
            score = quality_wallets.get(wallet_id, self._number(position, ["score", "wallet_score", "walletScore"], 50.0))
            item = {"wallet": wallet_id, "score": score, "source": "position_feed"}
            if direction == "buy":
                confirmations.append(item)
            elif direction == "sell":
                exits.append(item)
            elif direction == "risk":
                risks.append(item)

        if market_context["risk_alert"]:
            risks.append({"wallet": "future_fun_market", "score": market_context["score"], "source": "market_feed"})
        elif market_context["bias"] == "bullish":
            confirmations.append({"wallet": "future_fun_market", "score": market_context["score"], "source": "market_feed"})
        elif market_context["bias"] == "bearish":
            exits.append({"wallet": "future_fun_market", "score": market_context["score"], "source": "market_feed"})

        net = len(confirmations) - len(exits) - (len(risks) * 2)
        return {
            "pair": pair,
            "confirmations": confirmations[:10],
            "exits": exits[:10],
            "risks": risks[:10],
            "marketContext": market_context,
            "walletCount": len(wallets),
            "positionCount": len(positions),
            "marketCount": len(markets),
            "net": net,
        }

    def _edge_to_signal(self, pair: str, edge: dict[str, Any]) -> XSignal:
        confirmations = edge["confirmations"]
        exits = edge["exits"]
        risks = edge["risks"]
        market_context = edge.get("marketContext", {})
        if not confirmations and not exits and not risks and self.last_wallet_count:
            return self._wallet_metric_only_signal(pair, self._cache[1])
        if risks:
            return XSignal(
                pair=pair,
                score=25,
                state="risk_alert",
                risk_alert=True,
                reason=f"Future.fun wallet risk: {len(risks)} high-score wallet(s) show risk or exits.",
                provider=self.provider_name,
                provider_mock=False,
            )
        if exits and len(exits) >= max(1, self.settings.future_fun_min_confirming_wallets - 1) and len(exits) >= len(confirmations):
            score = max(20, 50 - min(25, len(exits) * 7))
            return XSignal(
                pair=pair,
                score=score,
                state="bearish",
                risk_alert=False,
                reason=f"Future.fun wallet intelligence is bearish: {len(exits)} exit/down signal(s), {len(confirmations)} confirming signal(s).",
                provider=self.provider_name,
                provider_mock=False,
            )
        if len(confirmations) < self.settings.future_fun_min_confirming_wallets:
            return XSignal(
                pair=pair,
                score=50,
                state="neutral",
                risk_alert=False,
                reason=f"Future.fun wallet intelligence has {len(confirmations)} confirming wallet(s); needs {self.settings.future_fun_min_confirming_wallets}.",
                provider=self.provider_name,
                provider_mock=True,
            )
        avg = sum(item["score"] for item in confirmations) / len(confirmations)
        score = max(0, min(100, avg + min(12, len(confirmations) * 2) - min(15, len(exits) * 4)))
        state = "bullish" if score >= 70 and len(confirmations) > len(exits) else "neutral"
        return XSignal(
            pair=pair,
            score=score,
            state=state,
            risk_alert=False,
            reason=self._edge_reason(confirmations, exits, score, market_context),
            provider=self.provider_name,
            provider_mock=False,
        )

    def _edge_reason(self, confirmations: list[dict[str, Any]], exits: list[dict[str, Any]], score: float, market_context: dict[str, Any]) -> str:
        position_confirms = sum(1 for item in confirmations if item.get("source") == "position_feed")
        market_confirms = sum(1 for item in confirmations if item.get("source") == "market_feed")
        wallet_confirms = len(confirmations) - position_confirms - market_confirms
        reason = (
            f"Future.fun wallet intelligence: {wallet_confirms} wallet metric confirmation(s), "
            f"{position_confirms} live position confirmation(s), {len(exits)} exit signal(s), score {score:.0f}."
        )
        if market_context.get("reason"):
            reason += f" Market context: {market_context['reason']}"
        return reason

    def _wallet_direction_for_base(self, wallet: dict[str, Any], base: str) -> str:
        best = "none"

        def visit(node: Any, context: str = "") -> None:
            nonlocal best
            if best == "risk":
                return
            if isinstance(node, dict):
                text = json.dumps(node, default=str).upper()
                if not self._mentions_base(text, base):
                    for value in node.values():
                        visit(value, context)
                    return
                lower = text.lower()
                if any(word in lower for word in RISK_WORDS):
                    best = "risk"
                    return
                if any(word in lower for word in SELL_WORDS):
                    best = "sell"
                if any(word in lower for word in BUY_WORDS):
                    best = "buy"
                for value in node.values():
                    visit(value, lower)
            elif isinstance(node, list):
                for item in node:
                    visit(item, context)
            elif isinstance(node, str):
                text = node.upper()
                if self._mentions_base(text, base):
                    lower = node.lower()
                    if any(word in lower for word in RISK_WORDS):
                        best = "risk"
                    elif any(word in lower for word in SELL_WORDS):
                        best = "sell"
                    elif any(word in lower for word in BUY_WORDS):
                        best = "buy"

        visit(wallet)
        return best

    def _position_direction_for_base(self, position: dict[str, Any], base: str) -> str:
        text = json.dumps(position, default=str)
        if not self._mentions_asset(text.upper(), base):
            return "none"
        lower = text.lower()
        side = str(position.get("side") or position.get("action") or "").lower()
        outcome = str(position.get("outcome") or position.get("answer") or "").lower()
        if not outcome:
            if "generic: down" in lower or '"down"' in lower or re.search(r"\bdown\b", str(position.get("market_title", "")).lower()):
                outcome = "down"
            elif "generic: up" in lower or '"up"' in lower:
                outcome = "up"
        if "up or down" in lower and outcome in {"up", "down"}:
            is_adding = side in {"buy", "long", "new", "adding", "open", "opening"} or any(word in lower for word in BUY_WORDS)
            is_reducing = side in {"sell", "short", "close", "closing", "scale out"} or any(word in lower for word in SELL_WORDS)
            if outcome == "down":
                if is_adding:
                    return "sell"
                if is_reducing:
                    return "buy"
            if outcome == "up":
                if is_adding:
                    return "buy"
                if is_reducing:
                    return "sell"
        if any(word in lower for word in RISK_WORDS):
            return "risk"
        if any(word in lower for word in SELL_WORDS):
            return "sell"
        if any(word in lower for word in BUY_WORDS):
            return "buy"
        if side in {"buy", "long", "new", "adding", "open", "opening"}:
            return "buy"
        if side in {"sell", "short", "close", "closing", "scale out"}:
            return "sell"
        return "none"

    def _market_context(self, base: str, markets: list[dict[str, Any]]) -> dict[str, Any]:
        relevant = [market for market in markets if self._market_mentions_base(market, base)]
        if not relevant:
            return {"bias": "none", "score": 50, "risk_alert": False, "reason": ""}
        bullish, bearish, risk = 0.0, 0.0, False
        titles: list[str] = []
        for market in relevant[:5]:
            title = str(market.get("title", "Future.fun market"))
            titles.append(title)
            title_lower = title.lower()
            yes = self._option_probability(market, "yes")
            no = self._option_probability(market, "no")
            if any(word in title_lower for word in ["hack", "exploit", "lawsuit", "ban", "delist", "crash"]):
                risk = True
            if any(word in title_lower for word in ["hit", "above", "reach", "new high", "all-time high", "ath"]):
                bullish += yes
                bearish += no * 0.75
            elif any(word in title_lower for word in ["below", "drop", "fall", "crash"]):
                bearish += yes
                bullish += no * 0.5
            else:
                bullish += yes * 0.5
                bearish += no * 0.5
        total = bullish + bearish
        if risk:
            return {"bias": "risk", "score": 25, "risk_alert": True, "reason": f"{len(relevant)} relevant market(s), risk language detected."}
        if total <= 0:
            return {"bias": "neutral", "score": 50, "risk_alert": False, "reason": f"{len(relevant)} relevant market(s), no clear odds bias."}
        bullish_ratio = bullish / total
        if bullish_ratio >= 0.58:
            score = 55 + min(25, (bullish_ratio - 0.58) * 100)
            return {"bias": "bullish", "score": score, "risk_alert": False, "reason": f"{len(relevant)} relevant market(s) lean bullish; top: {titles[0]}"}
        if bullish_ratio <= 0.42:
            score = 55 + min(25, (0.42 - bullish_ratio) * 100)
            return {"bias": "bearish", "score": score, "risk_alert": False, "reason": f"{len(relevant)} relevant market(s) lean bearish; top: {titles[0]}"}
        return {"bias": "neutral", "score": 50, "risk_alert": False, "reason": f"{len(relevant)} relevant market(s) are mixed."}

    def _market_mentions_base(self, market: dict[str, Any], base: str) -> bool:
        return self._mentions_asset(json.dumps(market, default=str).upper(), base)

    def _mentions_asset(self, text: str, base: str) -> bool:
        aliases = ASSET_ALIASES.get(base, {base})
        return any(self._mentions_base(text, alias) for alias in aliases)

    def _option_probability(self, market: dict[str, Any], name: str) -> float:
        for option in market.get("options", []):
            if isinstance(option, dict) and str(option.get("name", "")).lower() == name:
                return self._number(option, ["probability", "prob"], 0.0)
        return 0.0

    def _mentions_base(self, text: str, base: str) -> bool:
        return bool(re.search(rf"(^|[^A-Z0-9]){re.escape(base)}([^A-Z0-9]|$)", text))

    def _wallet_risk(self, wallet: dict[str, Any]) -> bool:
        text = json.dumps(wallet, default=str).lower()
        return any(word in text for word in RISK_WORDS)

    def _wallet_id(self, wallet: dict[str, Any]) -> str:
        for key in ["address", "wallet", "walletAddress", "account", "trader"]:
            value = wallet.get(key)
            if value:
                return str(value)
        return "unknown"

    def _number(self, data: dict[str, Any], keys: list[str], default: float) -> float:
        for key in keys:
            if key in data:
                try:
                    return self._parse_number(data[key])
                except (TypeError, ValueError):
                    return default
        return default

    def _parse_number(self, value: Any) -> float:
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip().replace(",", "")
        sign = -1 if text.startswith("-") else 1
        text = text.replace("$", "").replace("+", "").replace("-", "").replace("%", "").strip()
        multiplier = 1.0
        if text.upper().endswith("K"):
            multiplier = 1_000.0
            text = text[:-1]
        elif text.upper().endswith("M"):
            multiplier = 1_000_000.0
            text = text[:-1]
        elif text.upper().endswith("B"):
            multiplier = 1_000_000_000.0
            text = text[:-1]
        return sign * float(text) * multiplier
