import base64
import hashlib
import hmac
import time
from urllib.parse import urlencode
import httpx
from app.config import Settings
from app.exchange.kraken_types import PAIR_MAP, kraken_pair, register_pair_map


class KrakenApiError(RuntimeError):
    pass


class KrakenRestClient:
    public_url = "https://api.kraken.com/0/public"
    private_url = "https://api.kraken.com/0/private"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = httpx.AsyncClient(timeout=15)
        self._pair_assets: dict[str, dict] = {}

    async def close(self) -> None:
        await self.client.aclose()

    def _headers(self, path: str, data: dict[str, str]) -> dict[str, str]:
        if not self.settings.kraken_api_key or not self.settings.kraken_api_secret:
            raise KrakenApiError("Kraken API key and secret are required for private endpoints.")
        postdata = urlencode(data)
        encoded = (data["nonce"] + postdata).encode()
        message = path.encode() + hashlib.sha256(encoded).digest()
        secret = base64.b64decode(self.settings.kraken_api_secret)
        signature = hmac.new(secret, message, hashlib.sha512)
        return {
            "API-Key": self.settings.kraken_api_key,
            "API-Sign": base64.b64encode(signature.digest()).decode(),
            "Content-Type": "application/x-www-form-urlencoded",
        }

    async def _public(self, endpoint: str, params: dict | None = None) -> dict:
        response = await self.client.get(f"{self.public_url}/{endpoint}", params=params or {})
        response.raise_for_status()
        payload = response.json()
        if payload.get("error"):
            raise KrakenApiError("; ".join(payload["error"]))
        return payload.get("result", {})

    async def _private(self, endpoint: str, data: dict | None = None) -> dict:
        path = f"/0/private/{endpoint}"
        payload = {"nonce": str(int(time.time() * 1000)), **(data or {})}
        response = await self.client.post(
            f"{self.private_url}/{endpoint}",
            content=urlencode(payload),
            headers=self._headers(path, payload),
        )
        response.raise_for_status()
        result = response.json()
        if result.get("error"):
            raise KrakenApiError("; ".join(result["error"]))
        return result.get("result", {})

    async def get_ticker(self, pair: str) -> dict:
        result = await self._public("Ticker", {"pair": kraken_pair(pair)})
        data = next(iter(result.values()))
        bid, ask, last = float(data["b"][0]), float(data["a"][0]), float(data["c"][0])
        volume_24h = float(data["v"][1]) if data.get("v") else 0.0
        return {"pair": pair, "bid": bid, "ask": ask, "last": last, "spread_pct": ((ask - bid) / last) * 100, "volume_24h": volume_24h, "source": "kraken"}

    async def get_tickers(self, pairs: list[str]) -> dict[str, dict]:
        tickers: dict[str, dict] = {}
        code_to_pair = {kraken_pair(pair): pair for pair in pairs}
        codes = list(code_to_pair.keys())
        for index in range(0, len(codes), 50):
            chunk = codes[index:index + 50]
            result = await self._public("Ticker", {"pair": ",".join(chunk)})
            for result_key, data in result.items():
                friendly = code_to_pair.get(result_key)
                if not friendly:
                    for code, pair in code_to_pair.items():
                        if result_key == code or result_key.replace("/", "") == code:
                            friendly = pair
                            break
                if not friendly:
                    continue
                bid, ask, last = float(data["b"][0]), float(data["a"][0]), float(data["c"][0])
                volume_24h = float(data["v"][1]) if data.get("v") else 0.0
                tickers[friendly] = {
                    "pair": friendly,
                    "bid": bid,
                    "ask": ask,
                    "last": last,
                    "spread_pct": ((ask - bid) / last) * 100,
                    "volume_24h": volume_24h,
                    "source": "kraken",
                }
        return tickers

    async def get_ohlc(self, pair: str, interval: int = 1) -> dict:
        return await self._public("OHLC", {"pair": kraken_pair(pair), "interval": interval})

    async def get_order_book(self, pair: str, count: int = 25) -> dict:
        return await self._public("Depth", {"pair": kraken_pair(pair), "count": count})

    async def fetch_pair_minimums(self) -> dict[str, float]:
        """
        Returns a dict mapping friendly pair → minimum order volume (in base currency).
        Also stores cost minimums (in quote currency) in self._pair_costmins.
        """
        result = await self._public("AssetPairs")
        minimums: dict[str, float] = {}
        costmins: dict[str, float] = {}
        for friendly, kraken_code in PAIR_MAP.items():
            for key, meta in result.items():
                # Match strictly by Kraken internal key, altname, or wsname.
                altname = meta.get("altname", "")
                wsname  = meta.get("wsname", "")
                if key == kraken_code or altname == kraken_code or wsname == kraken_code:
                    try:
                        minimums[friendly] = float(meta["ordermin"])
                    except (KeyError, TypeError, ValueError):
                        pass
                    try:
                        costmins[friendly] = float(meta["costmin"])
                    except (KeyError, TypeError, ValueError):
                        pass
                    break
        self._pair_costmins = costmins
        return minimums

    async def fetch_tradable_usd_pairs(self) -> list[str]:
        if getattr(self, "_pair_minimums", None):
            return dict(self._pair_minimums)
        result = await self._public("AssetPairs")
        pairs: list[str] = []
        pair_assets: dict[str, dict] = {}
        costmins: dict[str, float] = {}
        minimums: dict[str, float] = {}
        fiat_bases = {"USD", "EUR", "GBP", "AUD", "CAD", "CHF", "JPY", "BRL"}
        for key, meta in result.items():
            if meta.get("status", "online") != "online":
                continue
            wsname = meta.get("wsname", "")
            if "/" not in wsname:
                continue
            base, quote = wsname.split("/", 1)
            if quote not in {"USD", "ZUSD"}:
                continue
            if base in fiat_bases and not self.settings.include_kraken_forex_pairs:
                continue
            if key.endswith(".d") or ".d" in key:
                continue
            friendly_base = "BTC" if base == "XBT" else base
            friendly = f"{friendly_base}/USD"
            try:
                minimums[friendly] = float(meta.get("ordermin", 0) or 0)
            except (TypeError, ValueError):
                minimums[friendly] = 0.0
            try:
                costmins[friendly] = float(meta.get("costmin", 0) or 0)
            except (TypeError, ValueError):
                pass
            register_pair_map(friendly, key)
            pair_assets[friendly] = {
                "balance_key": meta.get("base", base),
                "kraken_codes": {key, meta.get("altname", ""), wsname, wsname.replace("/", "")},
                "ordermin": minimums[friendly],
                "costmin": costmins.get(friendly),
            }
            pairs.append(friendly)
        self._pair_assets = pair_assets
        self._pair_costmins = costmins
        self._pair_minimums = minimums
        return sorted(set(pairs))

    async def fetch_arbitrage_pairs(self, assets: list[str]) -> list[str]:
        result = await self._public("AssetPairs")
        allowed = {self._friendly_asset(asset) for asset in assets}
        pairs: list[str] = []
        pair_assets: dict[str, dict] = dict(self._pair_assets)
        costmins: dict[str, float] = getattr(self, "_pair_costmins", {})
        minimums: dict[str, float] = getattr(self, "_pair_minimums", {})
        for key, meta in result.items():
            if meta.get("status", "online") != "online":
                continue
            if key.endswith(".d") or ".d" in key:
                continue
            wsname = meta.get("wsname", "")
            if "/" not in wsname:
                continue
            base, quote = [self._friendly_asset(part) for part in wsname.split("/", 1)]
            if base not in allowed or quote not in allowed:
                continue
            friendly = f"{base}/{quote}"
            register_pair_map(friendly, key)
            pair_assets[friendly] = {
                "balance_key": meta.get("base", base),
                "kraken_codes": {key, meta.get("altname", ""), wsname, wsname.replace("/", "")},
            }
            try:
                minimums[friendly] = float(meta.get("ordermin", 0) or 0)
            except (TypeError, ValueError):
                minimums[friendly] = 0.0
            try:
                costmins[friendly] = float(meta.get("costmin", 0) or 0)
            except (TypeError, ValueError):
                pass
            pairs.append(friendly)
        self._pair_assets = pair_assets
        self._pair_costmins = costmins
        self._pair_minimums = minimums
        return sorted(set(pairs))

    def _friendly_asset(self, asset: str) -> str:
        normalized = asset.upper().strip()
        aliases = {
            "XBT": "BTC",
            "XXBT": "BTC",
            "XETH": "ETH",
            "ZUSD": "USD",
            "ZEUR": "EUR",
            "ZGBP": "GBP",
            "ZCAD": "CAD",
            "ZAUD": "AUD",
            "ZJPY": "JPY",
            "USDT": "USDT",
            "USDC": "USDC",
        }
        return aliases.get(normalized, normalized.removeprefix("X") if len(normalized) > 3 and normalized.startswith("X") else normalized)

    def pair_assets(self) -> dict[str, dict]:
        return dict(self._pair_assets)

    async def get_balance(self) -> dict:
        return await self._private("Balance")

    async def get_open_orders(self) -> dict:
        return await self._private("OpenOrders")

    async def get_recent_trades(self) -> dict:
        return await self._private("TradesHistory")

    async def get_all_trades(self) -> dict:
        """Fetch full trade history by paginating with offset until exhausted."""
        all_trades: dict = {}
        offset = 0
        while True:
            result = await self._private("TradesHistory", {"ofs": str(offset)})
            batch = result.get("trades", {})
            if not batch:
                break
            all_trades.update(batch)
            count = result.get("count", 0)
            offset += len(batch)
            if offset >= count or len(batch) == 0:
                break
        return {"trades": all_trades}

    async def add_order(
        self,
        pair: str,
        side: str,
        ordertype: str,
        volume: float,
        price: float | None = None,
        validate: bool = False,
        timeinforce: str | None = None,
    ) -> dict:
        if ordertype == "market" and not self.settings.allow_market_orders:
            raise KrakenApiError("Market orders are disabled. Set ALLOW_MARKET_ORDERS=true only if you understand slippage risk.")
        data: dict[str, str] = {
            "pair": kraken_pair(pair),
            "type": side,
            "ordertype": ordertype,
            "volume": f"{volume:.10f}".rstrip("0").rstrip("."),
            "validate": "true" if validate else "false",
        }
        if price is not None and ordertype in {"limit", "stop-loss", "take-profit", "trailing-stop"}:
            data["price"] = str(price)
        if timeinforce:
            data["timeinforce"] = timeinforce
        return await self._private("AddOrder", data)

    async def cancel_order(self, txid: str) -> dict:
        return await self._private("CancelOrder", {"txid": txid})

    async def cancel_all_orders(self) -> dict:
        return await self._private("CancelAll")
