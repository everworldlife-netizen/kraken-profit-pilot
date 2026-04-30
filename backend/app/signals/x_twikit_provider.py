from pathlib import Path

from app.models.schemas import XSignal
from app.signals.sentiment import classify_text
from app.signals.x_provider_base import XProviderBase
from app.signals.x_score import calculate_x_score


SEARCH_TERMS = {
    "BTC/USD": ["Bitcoin BTC", "$BTC crypto"],
    "ETH/USD": ["Ethereum ETH", "$ETH crypto"],
    "SOL/USD": ["Solana SOL", "$SOL crypto"],
    "XRP/USD": ["XRP Ripple", "$XRP crypto"],
    "DOGE/USD": ["Dogecoin DOGE", "$DOGE crypto"],
}
DEFAULT_TERMS = ["crypto Bitcoin"]


class TwikitProvider(XProviderBase):
    provider_name = "twikit"
    live_feed = True

    def __init__(
        self,
        username: str,
        email: str,
        password: str,
        cookies_file: str = "backend/x_cookies.json",
    ) -> None:
        try:
            from twikit import Client

            self.Client = Client
            self.available = True
        except Exception:
            self.available = False
            self.live_feed = False
            return
        self.username = username
        self.email = email
        self.password = password
        self.cookies_file = Path(cookies_file)
        self._client = None

    async def _get_client(self):
        if self._client is not None:
            return self._client
        from twikit import Client

        client = Client(language="en-US")
        if self.cookies_file.exists():
            client.load_cookies(str(self.cookies_file))
        else:
            await client.login(
                auth_info_1=self.username,
                auth_info_2=self.email,
                password=self.password,
            )
            self.cookies_file.parent.mkdir(parents=True, exist_ok=True)
            client.save_cookies(str(self.cookies_file))
        self._client = client
        return client

    async def latest(self, pairs: list[str]) -> list[XSignal]:
        if not self.available:
            return []
        try:
            client = await self._get_client()
            results: list[XSignal] = []
            for pair in pairs:
                terms = SEARCH_TERMS.get(pair, DEFAULT_TERMS)
                posts = []
                for term in terms[:1]:
                    tweets = await client.search_tweet(term, product="Latest", count=10)
                    for tweet in tweets:
                        text = getattr(tweet, "text", "") or ""
                        sentiment = classify_text(text)
                        if sentiment.get("spam"):
                            continue
                        posts.append(
                            {
                                "text": text,
                                "credibility": 65,
                                "engagement": min(
                                    100,
                                    int(getattr(tweet, "favorite_count", 0) or 0) // 10 + 30,
                                ),
                            }
                        )
                if not posts:
                    posts = [{"text": "neutral market conditions", "credibility": 50, "engagement": 30}]
                scored = calculate_x_score(posts)
                results.append(
                    XSignal(
                        pair=pair,
                        score=scored["score"],
                        state=scored["state"],
                        risk_alert=scored["risk_alert"],
                        reason=scored["reason"],
                        provider=self.provider_name,
                        provider_mock=False,
                    )
                )
            return results
        except Exception:
            return []
