import base64
import hashlib
import hmac
import time
from urllib.parse import urlencode
import httpx
from app.config import Settings
from app.exchange.kraken_types import PAIR_MAP, kraken_pair


class KrakenApiError(RuntimeError):
    pass


class KrakenRestClient:
    public_url = "https://api.kraken.com/0/public"
    private_url = "https://api.kraken.com/0/private"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = httpx.AsyncClient(timeout=15)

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
        return {"pair": pair, "bid": bid, "ask": ask, "last": last, "spread_pct": ((ask - bid) / last) * 100, "source": "kraken"}

    async def get_ohlc(self, pair: str, interval: int = 1) -> dict:
        return await self._public("OHLC", {"pair": kraken_pair(pair), "interval": interval})

    async def get_order_book(self, pair: str, count: int = 25) -> dict:
        return await self._public("Depth", {"pair": kraken_pair(pair), "count": count})

    async def fetch_pair_minimums(self) -> dict[str, float]:
        result = await self._public("AssetPairs")
        minimums: dict[str, float] = {}
        for friendly, kraken_code in PAIR_MAP.items():
            for key, meta in result.items():
                identifiers = {key, meta.get("altname", ""), meta.get("wsname", ""), kraken_code}
                if kraken_code in identifiers or friendly in identifiers:
                    try:
                        minimums[friendly] = float(meta["ordermin"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    break
        for key, meta in result.items():
            try:
                minimums.setdefault(key, float(meta["ordermin"]))
                if meta.get("wsname"):
                    minimums.setdefault(meta["wsname"], float(meta["ordermin"]))
            except (KeyError, TypeError, ValueError):
                continue
        return minimums

    async def get_balance(self) -> dict:
        return await self._private("Balance")

    async def get_open_orders(self) -> dict:
        return await self._private("OpenOrders")

    async def get_recent_trades(self) -> dict:
        return await self._private("TradesHistory")

    async def add_order(
        self,
        pair: str,
        side: str,
        ordertype: str,
        volume: float,
        price: float | None = None,
        validate: bool = False,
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
        return await self._private("AddOrder", data)

    async def cancel_order(self, txid: str) -> dict:
        return await self._private("CancelOrder", {"txid": txid})

    async def cancel_all_orders(self) -> dict:
        return await self._private("CancelAll")
