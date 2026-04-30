import json
from sqlalchemy.orm import Session
from app.models.db_models import BotEvent


def log_event(db: Session | None, kind: str, payload: dict) -> None:
    if db is None:
        return
    db.add(BotEvent(kind=kind, payload=json.dumps(payload, default=str)))
    db.commit()
