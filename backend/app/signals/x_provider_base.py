from abc import ABC, abstractmethod
from app.models.schemas import XSignal


class XProviderBase(ABC):
    @abstractmethod
    async def latest(self, pairs: list[str]) -> list[XSignal]:
        raise NotImplementedError
