from app.signals.x_score import calculate_x_score


def test_bullish_signal_raises_score():
    result = calculate_x_score([{"text": "Bitcoin breakout accumulation whale support", "credibility": 90, "engagement": 80} for _ in range(5)])
    assert result["score"] >= 70


def test_risk_words_trigger_risk_alert():
    result = calculate_x_score([{"text": "Solana exploit and outage risk", "credibility": 80, "engagement": 80}])
    assert result["risk_alert"] is True
    assert result["state"] == "risk_alert"


def test_spam_penalty_reduces_score():
    clean = calculate_x_score([{"text": "Ethereum ETF breakout", "credibility": 80, "engagement": 80}])
    spam = calculate_x_score([{"text": "Ethereum ETF breakout 100x guaranteed dm me", "credibility": 80, "engagement": 80}])
    assert spam["score"] < clean["score"]
