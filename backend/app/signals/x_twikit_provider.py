import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from app.models.schemas import XSignal
from app.signals.sentiment import classify_text
from app.signals.x_provider_base import XProviderBase
from app.signals.x_score import calculate_x_score

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level provider state --- exposed via get_x_status() --- /api/status
# ---------------------------------------------------------------------------
_provider_state: Literal["LIVE", "DEGRADED_TO_MOCK", "MOCK"] = "MOCK"
_last_error: str | None = None
_last_login_attempt: str | None = None  # ISO-8601 UTC

# Rate-limit backoff: if X returns 429, skip searches for _RATE_LIMIT_WINDOW seconds.
_RATE_LIMIT_WINDOW = 900  # 15 minutes
_rate_limited_until: float = 0.0   # epoch seconds


def get_x_status() -> dict[str, Any]:
    """Return the real X provider health for /api/status."""
    remaining = max(0.0, _rate_limited_until - time.monotonic())
    return {
        "x_provider_state": _provider_state,
        "x_last_error": _last_error,
        "x_last_login_attempt": _last_login_attempt,
        "x_rate_limit_backoff_seconds": round(remaining) if remaining else None,
    }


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
        cookies_file: str = "x_cookies.json",
    ) -> None:
        try:
            from twikit import Client

            self.Client = Client
            self.available = True
        except Exception:
            logger.exception("twikit package not importable --- X provider disabled")
            self.available = False
            self.live_feed = False
            return
        self.username = username
        self.email = email
        self.password = password
        self.cookies_file = Path(cookies_file)
        self._client = None
        # Cache: last successful signals so we can replay during rate-limit backoff
        self._cached_signals: list[XSignal] = []

    async def _get_client(self):
        global _provider_state, _last_error, _last_login_attempt

        if self._client is not None:
            return self._client

        _last_login_attempt = datetime.now(timezone.utc).isoformat()
        try:
            from twikit import Client

            client = Client(language="en-US")
            if self.cookies_file.exists():
                logger.info("Twikit: loading cookies from %s", self.cookies_file)
                client.load_cookies(str(self.cookies_file))
            else:
                logger.info(
                    "Twikit: no cookies at %s --- attempting password login (this may trigger "
                    "an X security challenge; run backend/scripts/twikit_login.py if it does)",
                    self.cookies_file,
                )
                await client.login(
                    auth_info_1=self.username,
                    auth_info_2=self.email,
                    password=self.password,
                )
                self.cookies_file.parent.mkdir(parents=True, exist_ok=True)
                client.save_cookies(str(self.cookies_file))
                logger.info("Twikit: cookies saved to %s", self.cookies_file)

            self._client = client
            _provider_state = "LIVE"
            _last_error = None
            logger.info("Twikit: authenticated successfully")
            return client

        except Exception:
            _last_error = _truncate_exc()
            _provider_state = "DEGRADED_TO_MOCK"
            logger.exception(
                "Twikit live feed failed, falling back to mock. "
                "Run: python -m backend.scripts.twikit_login  to bootstrap cookies manually. "
                "last_error=%s",
                _last_error,
            )
            self._client = None
            raise  # re-raise so latest() knows login failed

    async def latest(self, pairs: list[str]) -> list[XSignal]:
        global _provider_state, _last_error, _rate_limited_until  # noqa: PLW0603

        if not self.available:
            return []

        # ------ Rate-limit backoff: return cached signals without hitting X ------------------
        if time.monotonic() < _rate_limited_until:
            remaining = round(_rate_limited_until - time.monotonic())
            logger.debug("Twikit: rate-limit backoff active, %ds remaining; replaying cache", remaining)
            if self._cached_signals:
                return self._cached_signals
            # No cache yet --- fall through to mock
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
            # Successful fetch --- update cache and clear any lingering error
            self._cached_signals = results
            _last_error = None
            return results

        except Exception as exc:
            exc_name = type(exc).__name__
            _last_error = _truncate_exc()

            if "TooManyRequests" in exc_name or "429" in str(exc):
                # ------ Rate limited by X ---------------------------------------------------------------------------------------------------------------
                _rate_limited_until = time.monotonic() + _RATE_LIMIT_WINDOW
                logger.warning(
                    "Twikit: X rate-limited (429). Backing off %ds. "
                    "Will replay %d cached signals until limit clears.",
                    _RATE_LIMIT_WINDOW,
                    len(self._cached_signals),
                )
                # Keep _provider_state = LIVE --- the session is valid, just throttled
                # Keep self._client --- no need to re-auth
                return self._cached_signals or []

            # ------ Any other error: degrade to mock ------------------------------------------------------------------------------
            _provider_state = "DEGRADED_TO_MOCK"
            logger.exception(
                "Twikit live feed failed during signal fetch, falling back to mock. "
                "last_error=%s",
                _last_error,
            )
            self._client = None  # force re-auth on next poll
            return []


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _truncate_exc(max_chars: int = 300) -> str:
    import traceback
    return traceback.format_exc()[-max_chars:]
