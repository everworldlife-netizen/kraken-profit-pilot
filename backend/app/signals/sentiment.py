BULLISH = {"breakout", "accumulation", "whale", "etf", "bounce", "support", "rally"}
BEARISH = {"dump", "selloff", "lawsuit", "delisting", "liquidation", "outage"}
RISK = {"hack", "exploit", "halt", "lawsuit", "delisting", "outage"}
SPAM = {"100x", "guaranteed", "airdrop", "dm me", "pump group"}


def social_feed_startup_message(provider_name: str, live_feed: bool) -> str:
    state = "LIVE" if live_feed else "DEGRADED_TO_MOCK"
    return f"Social signal feed status: provider={provider_name} state={state}"


def classify_text(text: str) -> dict:
    t = text.lower()
    bullish = sum(word in t for word in BULLISH)
    bearish = sum(word in t for word in BEARISH)
    risk = any(word in t for word in RISK)
    spam = any(word in t for word in SPAM)
    sentiment = "bullish" if bullish > bearish else "bearish" if bearish > bullish else "neutral"
    return {"sentiment": sentiment, "risk_alert": risk, "spam": spam, "bullish_hits": bullish, "bearish_hits": bearish}
