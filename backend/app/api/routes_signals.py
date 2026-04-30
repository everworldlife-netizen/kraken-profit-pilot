from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import Signal

router = APIRouter(prefix="/api/signals", tags=["signals"])


@router.get("")
async def signals(db: Session = Depends(get_db)):
    return db.query(Signal).order_by(Signal.created_at.desc()).limit(200).all()


@router.get("/latest")
async def latest(db: Session = Depends(get_db)):
    return db.query(Signal).order_by(Signal.created_at.desc()).limit(20).all()


@router.get("/{pair:path}")
async def by_pair(pair: str, db: Session = Depends(get_db)):
    return db.query(Signal).filter(Signal.pair == pair).order_by(Signal.created_at.desc()).limit(50).all()
