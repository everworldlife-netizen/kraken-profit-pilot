import asyncio
from typing import Any


class EventBus:
    def __init__(self) -> None:
        self.clients: set[asyncio.Queue] = set()

    async def connect(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=20)
        self.clients.add(queue)
        return queue

    def disconnect(self, queue: asyncio.Queue) -> None:
        self.clients.discard(queue)

    async def broadcast(self, message: dict[str, Any]) -> None:
        for queue in list(self.clients):
            if queue.full():
                _ = queue.get_nowait()
            await queue.put(message)


event_bus = EventBus()
