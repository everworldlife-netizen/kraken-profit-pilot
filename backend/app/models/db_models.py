from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class JsonEventMixin:
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    kind: Mapped[str] = mapped_column(String(80), index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")


class BotEvent(JsonEventMixin, Base):
    __tablename__ = "bot_events"


class Tick(JsonEventMixin, Base):
    __tablename__ = "ticks"
    pair: Mapped[str] = mapped_column(String(20), index=True, default="")
    price: Mapped[float] = mapped_column(Float, default=0)


class Signal(JsonEventMixin, Base):
    __tablename__ = "signals"
    pair: Mapped[str] = mapped_column(String(20), index=True, default="")
    score: Mapped[float] = mapped_column(Float, default=0)
    state: Mapped[str] = mapped_column(String(40), default="neutral")


class Opportunity(JsonEventMixin, Base):
    __tablename__ = "opportunities"
    pair: Mapped[str] = mapped_column(String(20), index=True, default="")
    score: Mapped[float] = mapped_column(Float, default=0)
    action: Mapped[str] = mapped_column(String(20), default="wait")


class Order(JsonEventMixin, Base):
    __tablename__ = "orders"
    pair: Mapped[str] = mapped_column(String(20), index=True, default="")
    side: Mapped[str] = mapped_column(String(10), default="")
    ordertype: Mapped[str] = mapped_column(String(30), default="limit")
    volume: Mapped[float] = mapped_column(Float, default=0)
    price: Mapped[float] = mapped_column(Float, default=0)
    txid: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(40), default="created")
    live: Mapped[bool] = mapped_column(Boolean, default=False)


class Trade(JsonEventMixin, Base):
    __tablename__ = "trades"
    pair: Mapped[str] = mapped_column(String(20), index=True, default="")
    side: Mapped[str] = mapped_column(String(10), default="")
    price: Mapped[float] = mapped_column(Float, default=0)
    volume: Mapped[float] = mapped_column(Float, default=0)
    pnl: Mapped[float] = mapped_column(Float, default=0)


class Position(JsonEventMixin, Base):
    __tablename__ = "positions"
    pair: Mapped[str] = mapped_column(String(20), index=True, default="")
    quantity: Mapped[float] = mapped_column(Float, default=0)
    avg_entry: Mapped[float] = mapped_column(Float, default=0)
    market_value: Mapped[float] = mapped_column(Float, default=0)


class Session(JsonEventMixin, Base):
    __tablename__ = "sessions"


class StrategyVersion(JsonEventMixin, Base):
    __tablename__ = "strategy_versions"
    version: Mapped[str] = mapped_column(String(30), default="v1.0")
    status: Mapped[str] = mapped_column(String(30), default="shadow")


class ShadowResult(JsonEventMixin, Base):
    __tablename__ = "shadow_results"


class SettingsAudit(JsonEventMixin, Base):
    __tablename__ = "settings_audit"
