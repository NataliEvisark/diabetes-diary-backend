from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, datetime, timedelta

from app.database import get_db
from app import schemas, crud, models
from app.auth import get_current_user

router = APIRouter(prefix="/glucose", tags=["glucose"])


@router.post("/", response_model=schemas.GlucoseResponse)
async def create_glucose_measurement(
        glucose: schemas.GlucoseCreate,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Добавить новое измерение глюкозы
    """
    try:
        return crud.add_glucose(db=db, glucose=glucose, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=List[schemas.GlucoseResponse])
async def get_glucose_measurements(
        skip: int = Query(0, ge=0, description="Пропустить первые N записей"),
        limit: int = Query(100, ge=1, le=1000, description="Количество записей"),
        start_date: Optional[date] = Query(None, description="Начальная дата (YYYY-MM-DD)"),
        end_date: Optional[date] = Query(None, description="Конечная дата (YYYY-MM-DD)"),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить историю измерений глюкозы
    """
    # Если указаны даты, получаем за период
    if start_date and end_date:
        if start_date > end_date:
            raise HTTPException(status_code=400, detail="Начальная дата должна быть раньше конечной")

        records = crud.get_glucose_by_period(
            db=db,
            user_id=current_user.id,
            start_date=start_date,
            end_date=end_date
        )
        return records[:limit]

    # Иначе получаем последние записи
    return crud.get_glucose_records(
        db=db,
        user_id=current_user.id,
        skip=skip,
        limit=limit
    )


@router.get("/today", response_model=List[schemas.GlucoseResponse])
async def get_today_glucose(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить измерения глюкозы за сегодня
    """
    today = date.today()
    return crud.get_glucose_by_period(
        db=db,
        user_id=current_user.id,
        start_date=today,
        end_date=today
    )


@router.get("/last-week", response_model=List[schemas.GlucoseResponse])
async def get_last_week_glucose(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить измерения глюкозы за последние 7 дней
    """
    end_date = date.today()
    start_date = end_date - timedelta(days=7)

    return crud.get_glucose_by_period(
        db=db,
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date
    )


@router.get("/{glucose_id}", response_model=schemas.GlucoseResponse)
async def get_glucose_by_id(
        glucose_id: int,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить конкретное измерение глюкозы по ID
    """
    glucose_record = db.query(models.Glucose).filter(
        models.Glucose.id == glucose_id,
        models.Glucose.user_id == current_user.id
    ).first()

    if not glucose_record:
        raise HTTPException(status_code=404, detail="Измерение не найдено")

    return glucose_record


@router.delete("/{glucose_id}")
async def delete_glucose_measurement(
        glucose_id: int,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Удалить измерение глюкозы
    """
    glucose_record = db.query(models.Glucose).filter(
        models.Glucose.id == glucose_id,
        models.Glucose.user_id == current_user.id
    ).first()

    if not glucose_record:
        raise HTTPException(status_code=404, detail="Измерение не найдено")

    db.delete(glucose_record)
    db.commit()

    return {"message": "Измерение удалено", "id": glucose_id}



@router.get("/statistics/summary")
async def get_glucose_statistics(
        days: int = Query(90, ge=1, le=90, description="Количество дней для анализа (макс 90)"),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить статистику по глюкозе за указанный период + расчетный HbA1c
    """
    from sqlalchemy import func
    from datetime import date, datetime, timedelta

    end_date = date.today()
    start_date = end_date - timedelta(days=days - 1)

    # Получаем все измерения глюкозы за период
    records = db.query(models.Glucose).filter(
        models.Glucose.user_id == current_user.id,
        func.date(models.Glucose.date) >= start_date,
        func.date(models.Glucose.date) <= end_date
    ).all()

    total_records = len(records)

    if total_records == 0:
        return {
            "period": f"{start_date} - {end_date}",
            "days": days,
            "total_records": 0,
            "average_value": 0,
            "min_value": 0,
            "max_value": 0,
            "estimated_hba1c": None,  # Рассчетный HbA1c
            "hba1c_message": "Недостаточно данных для расчета HbA1c",
            "measurement_stats": [],
            "daily_stats": []
        }

    # Рассчитываем среднюю глюкозу
    values = [r.value for r in records]
    avg_glucose = sum(values) / len(values)
    min_value = min(values)
    max_value = max(values)

    # ФОРМУЛА РАСЧЕТА HbA1c по средней глюкозе
    # HbA1c (%) = (Средняя глюкоза (ммоль/л) + 2.59) / 1.59
    estimated_hba1c = round((avg_glucose + 2.59) / 1.59, 1)

    # Интерпретация результата
    if estimated_hba1c < 6.0:
        hba1c_message = "📉 Отличный контроль! Целевой уровень достигнут"
    elif estimated_hba1c < 7.0:
        hba1c_message = "✅ Хороший контроль. Рекомендуется поддерживать"
    elif estimated_hba1c < 8.0:
        hba1c_message = "⚠️ Удовлетворительный контроль. Требуется коррекция"
    else:
        hba1c_message = "🔴 Высокий риск осложнений. Необходима консультация врача"

    # Статистика по типам измерений
    measurement_stats = []
    type_data = db.query(
        models.Glucose.measurement_type,
        func.count(models.Glucose.id).label('count'),
        func.avg(models.Glucose.value).label('average_value')
    ).filter(
        models.Glucose.user_id == current_user.id,
        func.date(models.Glucose.date) >= start_date,
        func.date(models.Glucose.date) <= end_date
    ).group_by(models.Glucose.measurement_type).all()

    for type_item in type_data:
        if type_item.measurement_type:  # пропускаем null
            measurement_stats.append({
                "measurement_type": type_item.measurement_type,
                "count": type_item.count,
                "average_value": round(float(type_item.average_value or 0), 1)
            })

    # Ежедневная статистика
    daily_stats = []
    daily_data = db.query(
        func.date(models.Glucose.date).label('date'),
        func.count(models.Glucose.id).label('count'),
        func.avg(models.Glucose.value).label('average_value'),
        func.min(models.Glucose.value).label('min_value'),
        func.max(models.Glucose.value).label('max_value')
    ).filter(
        models.Glucose.user_id == current_user.id,
        func.date(models.Glucose.date) >= start_date,
        func.date(models.Glucose.date) <= end_date
    ).group_by(func.date(models.Glucose.date)).order_by(func.date(models.Glucose.date).desc()).all()

    for day_item in daily_data:
        daily_stats.append({
            "date": day_item.date.isoformat(),
            "count": day_item.count,
            "average_value": round(float(day_item.average_value or 0), 1),
            "min_value": round(float(day_item.min_value or 0), 1),
            "max_value": round(float(day_item.max_value or 0), 1)
        })

    return {
        "period": f"{start_date} - {end_date}",
        "days": days,
        "total_records": total_records,
        "average_value": round(avg_glucose, 1),
        "min_value": round(min_value, 1),
        "max_value": round(max_value, 1),
        "estimated_hba1c": estimated_hba1c,  # <-- РАССЧИТАННЫЙ HbA1c
        "hba1c_message": hba1c_message,
        "measurement_stats": measurement_stats,
        "daily_stats": daily_stats
    }