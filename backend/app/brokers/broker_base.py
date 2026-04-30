from abc import ABC, abstractmethod


class BrokerBase(ABC):
    @abstractmethod
    async def place_order(self, pair: str, side: str, ordertype: str, volume: float, price: float | None, reason: str) -> dict:
        raise NotImplementedError

    @abstractmethod
    async def cancel_order(self, txid: str) -> dict:
        raise NotImplementedError
