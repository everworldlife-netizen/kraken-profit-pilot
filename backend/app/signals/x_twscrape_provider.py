from app.signals.x_mock_provider import MockXProvider


class TwscrapeProvider(MockXProvider):
    def __init__(self) -> None:
        try:
            import twscrape  # noqa: F401
            self.available = True
        except Exception:
            self.available = False
