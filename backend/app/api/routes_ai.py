import json
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.ai.claude_agent import get_market_insight, stream_chat

router = APIRouter(prefix="/api/ai", tags=["ai"])


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


@router.post("/chat")
async def ai_chat(req: ChatRequest):
    """Streaming chat endpoint. Returns SSE stream of Claude's response."""
    messages = [{"role": m.role, "content": m.content} for m in req.messages]

    async def sse_generator():
        async for chunk in stream_chat(messages):
            yield chunk

    return StreamingResponse(sse_generator(), media_type="text/event-stream")


@router.get("/insights")
async def ai_insights():
    """One-shot market analysis snapshot from Claude."""
    result = await get_market_insight()
    return result
