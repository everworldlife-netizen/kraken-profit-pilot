class KrakenWebSocketClient:
    """Architecture placeholder with REST fallback used by the engine today."""

    async def connect_public(self, pairs: list[str]) -> None:
        self.pairs = pairs

    async def close(self) -> None:
        return None
