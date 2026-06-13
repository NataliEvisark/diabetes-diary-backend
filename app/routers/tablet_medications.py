from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app import schemas, crud, models
from app.auth import get_current_user
from datetime import date
from sqlalchemy import func

router = APIRouter(prefix="/tablets", tags=["tablet_medications"])

@router.post("/", response_model=schemas.TabletMedicationResponse)
def create_medication(
    med: schemas.TabletMedicationCreate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return crud.add_tablet_medication(db, med, current_user.id)


@router.get("/", response_model=List[schemas.TabletMedicationResponse])
def get_medications(
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=1000),
        start_date: Optional[date] = Query(None, description="Начальная дата YYYY-MM-DD"),
        end_date: Optional[date] = Query(None, description="Конечная дата YYYY-MM-DD"),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    query = db.query(models.TabletMedication).filter(
        models.TabletMedication.user_id == current_user.id
    )
    if start_date:
        query = query.filter(func.date(models.TabletMedication.created_at) >= start_date)
    if end_date:
        query = query.filter(func.date(models.TabletMedication.created_at) <= end_date)

    return query.order_by(models.TabletMedication.created_at.desc()).offset(skip).limit(limit).all()


@router.delete("/{med_id}")
def delete_medication(
    med_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    med = crud.delete_tablet_medication(db, med_id, current_user.id)
    if not med:
        raise HTTPException(status_code=404, detail="Препарат не найден")
    return {"message": "Удалено"}