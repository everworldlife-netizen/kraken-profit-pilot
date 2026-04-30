import random
from app.models.schemas import XSignal
from app.signals.x_provider_base import XProviderBase
from app.signals.x_score import calculate_x_score


class MockXProvider(XProviderBase):
    provider_name = "mock"
    live_feed = False

    async def latest(self, pairs: list[str]) -> list[XSignal]:
        rows: list[XSignal] = []
        samples = [
            "Bitcoin support holding, accumulation and whale bids visible",
            "Ethereum ETF chatter and breakout setup",
            "Solana outage rumor watch, risk alert if confirmed",
            "Noisy 100x guaranteed pump group spam",
            "Market neutral while traders wait for direction",
        ]
        for pair in pairs:
            posts = [{"text": random.choice(samples), "credibility": random.randint(45, 85), "engagement": random.randint(20, 90)} for _ in range(random.randint(2, 5))]
            result = calculate_x_score(posts)
            rows.append(XSignal(pair=pair, score=result["score"], state=result["state"], risk_alert=result["risk_alert"], reason=result["reason"], provider=self.provider_name, provider_mock=not self.live_feed))
        return rows
