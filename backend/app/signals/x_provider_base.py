from abc import ABC, abstractmethod
from app.models.schemas import XSignal


class XProviderBase(ABC):
    provider_name = "base"
    live_feed = False

    @abstractmethod
    async def latest(self, pairs: list[str]) -> list[XSignal]:
        raise NotImplementedError
