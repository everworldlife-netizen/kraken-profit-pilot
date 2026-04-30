import csv
import io
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import Trade, Order, BotEvent

router = APIRouter(prefix="/api/journal", tags=["journal"])


@router.get("/trades")
async def trades(db: Session = Depends(get_db)):
    return db.query(Trade).order_by(Trade.created_at.desc()).limit(200).all()


@router.get("/orders")
async def orders(db: Session = Depends(get_db)):
    return db.query(Order).order_by(Order.created_at.desc()).limit(200).all()


@router.get("/events")
async def events(db: Session = Depends(get_db)):
    return db.query(BotEvent).order_by(BotEvent.created_at.desc()).limit(200).all()


@router.get("/export.csv")
async def export_csv(db: Session = Depends(get_db)):
    rows = db.query(Trade).order_by(Trade.created_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["time", "pair", "action", "price", "quantity", "pnl", "reason"])
    for row in rows:
        writer.writerow([row.created_at, row.pair, row.side, row.price, row.volume, row.pnl, row.payload])
    return Response(output.getvalue(), media_type="text/csv")
