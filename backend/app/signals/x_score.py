from app.signals.sentiment import classify_text


def calculate_x_score(posts: list[dict]) -> dict:
    if not posts:
        return {"score": 50.0, "state": "neutral", "risk_alert": False, "reason": "No strong social signal is available."}
    credibility = sum(p.get("credibility", 50) for p in posts) / len(posts)
    velocity = min(100, len(posts) * 15)
    engagement = min(100, sum(p.get("engagement", 10) for p in posts) / len(posts))
    catalyst = 0
    sentiment_points = 50
    spam_penalty = 0
    risk_penalty = 0
    risk_alert = False
    bullish = bearish = 0
    for post in posts:
        cls = classify_text(post.get("text", ""))
        bullish += cls["bullish_hits"]
        bearish += cls["bearish_hits"]
        if cls["sentiment"] == "bullish":
            sentiment_points += 8
        if cls["sentiment"] == "bearish":
            sentiment_points -= 10
        if cls["risk_alert"]:
            risk_alert = True
            risk_penalty += 35
        if cls["spam"]:
            spam_penalty += 25
        catalyst += (cls["bullish_hits"] + cls["bearish_hits"]) * 8
    raw = credibility * 0.35 + velocity * 0.25 + max(0, min(100, sentiment_points)) * 0.20 + engagement * 0.10 + min(100, catalyst) * 0.10
    score = max(0, min(100, raw - spam_penalty - risk_penalty))
    state = "risk_alert" if risk_alert else "bullish" if score >= 70 and bullish >= bearish else "bearish" if score < 45 or bearish > bullish else "neutral"
    reason = "X risk alert is active." if risk_alert else f"Social signal strength is {state} with score {score:.0f}."
    return {"score": score, "state": state, "risk_alert": risk_alert, "reason": reason}
