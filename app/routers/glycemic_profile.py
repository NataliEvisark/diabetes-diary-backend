from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, datetime, time
from fastapi.responses import JSONResponse

from app.database import get_db
from app import schemas, crud, models
from app.auth import get_current_user

router = APIRouter(prefix="/glycemic-profile", tags=["glycemic_profile"])


@router.post("/", response_model=schemas.GlycemicProfileResponse)
async def create_glycemic_profile(
        profile: schemas.GlycemicProfileCreate,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """Создать гликемический профиль"""
    try:
        # Проверяем, нет ли уже профиля за эту дату
        existing = crud.get_glycemic_profile_by_date(
            db, current_user.id, profile.profile_date or date.today()
        )
        if existing:
            # Если есть, обновляем
            return crud.update_glycemic_profile(
                db, existing.id, current_user.id, profile
            )

        return crud.add_glycemic_profile(db=db, profile=profile, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=List[schemas.GlycemicProfileResponse])
async def get_glycemic_profiles(
        limit: int = Query(30, ge=1, le=365),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """Получить историю гликемических профилей"""
    return crud.get_glycemic_profiles(db=db, user_id=current_user.id, limit=limit)


@router.get("/today")
async def get_today_profile(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """Получить профиль за сегодня (для заполнения)"""
    today = date.today()
    profile = crud.get_glycemic_profile_by_date(db, current_user.id, today)

    if not profile:
        # Создаем пустой профиль
        from app.schemas import GlycemicProfileCreate
        empty_profile = GlycemicProfileCreate(profile_date=today)
        profile = crud.add_glycemic_profile(db, empty_profile, current_user.id)

    return profile


@router.post("/night-measurement/{profile_id}")
async def add_night_measurement(
        profile_id: int,
        value: float = Query(..., ge=0, le=50),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Добавить ночной замер глюкозы (для будильника в 2:30)
    """
    # Проверяем время (должно быть между 2:00 и 4:00)
    current_hour = datetime.now().hour
    if not (2 <= current_hour <= 3):
        raise HTTPException(
            status_code=400,
            detail="Ночной замер можно добавить только с 2:00 до 3:00"
        )

    profile = db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.id == profile_id,
        models.GlycemicProfile.user_id == current_user.id
    ).first()

    if not profile:
        raise HTTPException(status_code=404, detail="Профиль не найден")

    profile.night_measurement = value
    db.commit()
    db.refresh(profile)

    return {"message": "Ночной замер добавлен", "value": value}


@router.get("/check-night-measurement")
async def check_night_measurement_needed(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Проверить, нужно ли сделать ночной замер (для будильника)
    """
    return crud.get_pending_night_measurement(db, current_user.id)


@router.get("/statistics")
async def get_glycemic_profile_statistics(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """Получить статистику по гликемическому профилю"""
    return crud.get_glycemic_profile_statistics(db, current_user.id)


@router.get("/chart-data")
async def get_profile_chart_data(
        days: int = Query(7, ge=1, le=30),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """Получить данные для построения графика гликемического профиля"""
    profiles = db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.user_id == current_user.id
    ).order_by(models.GlycemicProfile.profile_date.desc()).limit(days).all()

    # Подготовка данных для графика
    chart_data = {
        "dates": [],
        "morning_fasting": [],
        "after_breakfast": [],
        "after_lunch": [],
        "after_dinner": [],
        "night_measurement": []
    }

    for profile in reversed(profiles):
        chart_data["dates"].append(profile.profile_date.isoformat())
        chart_data["morning_fasting"].append(profile.morning_fasting)
        chart_data["after_breakfast"].append(profile.after_breakfast)
        chart_data["after_lunch"].append(profile.after_lunch)
        chart_data["after_dinner"].append(profile.after_dinner)
        chart_data["night_measurement"].append(profile.night_measurement)

    return chart_data