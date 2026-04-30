from pydantic import BaseModel, Field


class Ticker(BaseModel):
    pair: str
    bid: float
    ask: float
    last: float
    spread_pct: float
    source: str = "mock"


class XSignal(BaseModel):
    pair: str
    state: str
    score: float = Field(ge=0, le=100)
    reason: str
    risk_alert: bool = False


class OpportunityScore(BaseModel):
    pair: str
    score: float = Field(ge=0, le=100)
    action: str
    size_multiplier: float
    explanation: str


class RiskDecision(BaseModel):
    approved: bool
    reason: str
