from app.signals.x_mock_provider import MockXProvider


class TwikitProvider(MockXProvider):
    provider_name = "twikit"
    live_feed = False

    def __init__(self) -> None:
        try:
            import twikit  # noqa: F401
            self.available = True
        except Exception:
            self.available = False
