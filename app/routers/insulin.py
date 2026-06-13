
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, datetime, timedelta
from collections import defaultdict
from app.database import get_db
from app import schemas, crud, models
from app.auth import get_current_user
import pytz
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/insulin", tags=["insulin"])


@router.post("/", response_model=schemas.InsulinResponse)
async def create_insulin_record(
        insulin: schemas.InsulinCreate,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Добавить запись об инъекции инсулина
    """
    try:
        return crud.add_insulin(db=db, insulin=insulin, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=List[schemas.InsulinResponse])
async def get_insulin_records(
        skip: int = Query(0, ge=0, description="Пропустить первые N записей"),
        limit: int = Query(100, ge=1, le=1000, description="Количество записей"),
        insulin_type: Optional[str] = Query(None, description="Фильтр по типу инсулина"),
        date_filter: Optional[date] = Query(None, description="Фильтр по дате (YYYY-MM-DD)"),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить историю инъекций инсулина
    """
    query = db.query(models.Insulin).filter(
        models.Insulin.user_id == current_user.id
    )

    if insulin_type:
        query = query.filter(models.Insulin.insulin_type == insulin_type)

    if date_filter:
        query = query.filter(
            models.Insulin.injection_time >= datetime.combine(date_filter, datetime.min.time()),
            models.Insulin.injection_time <= datetime.combine(date_filter, datetime.max.time())
        )

    records = query.order_by(models.Insulin.injection_time.desc()).offset(skip).limit(limit).all()
    return records


@router.get("/today", response_model=List[schemas.InsulinResponse])
async def get_today_insulin(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить инъекции инсулина за сегодня
    """
    today = date.today()
    records = db.query(models.Insulin).filter(
        models.Insulin.user_id == current_user.id,
        models.Insulin.injection_time >= datetime.combine(today, datetime.min.time()),
        models.Insulin.injection_time <= datetime.combine(today, datetime.max.time())
    ).order_by(models.Insulin.injection_time.desc()).all()
    return records


@router.get("/{insulin_id}", response_model=schemas.InsulinResponse)
async def get_insulin_by_id(
        insulin_id: int,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить конкретную запись об инсулине по ID
    """
    insulin_record = db.query(models.Insulin).filter(
        models.Insulin.id == insulin_id,
        models.Insulin.user_id == current_user.id
    ).first()
    if not insulin_record:
        raise HTTPException(status_code=404, detail="Запись об инсулине не найдена")
    return insulin_record


@router.delete("/{insulin_id}")
async def delete_insulin_record(
        insulin_id: int,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Удалить запись об инъекции инсулина
    """
    insulin_record = db.query(models.Insulin).filter(
        models.Insulin.id == insulin_id,
        models.Insulin.user_id == current_user.id
    ).first()
    if not insulin_record:
        raise HTTPException(status_code=404, detail="Запись об инсулине не найдена")
    db.delete(insulin_record)
    db.commit()
    return {"message": "Запись об инсулине удалена", "id": insulin_id}


@router.get("/statistics/summary")
async def get_insulin_statistics(
        days: int = Query(7, ge=1, le=30),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    import pytz
    from datetime import timezone

    local_tz = pytz.timezone('Europe/Moscow')
    # Получаем сегодняшнюю дату в локальном времени
    today_local = datetime.now(local_tz).date()

    # Начало периода – today_local - days + 1
    start_date_local = today_local - timedelta(days=days - 1)
    start_date = datetime.combine(start_date_local, datetime.min.time(), tzinfo=local_tz)
    end_date = datetime.combine(today_local, datetime.max.time(), tzinfo=local_tz)

    # Конвертируем в UTC для запроса к БД (в БД время в UTC)
    start_utc = start_date.astimezone(pytz.UTC)
    end_utc = end_date.astimezone(pytz.UTC)

    records = db.query(models.Insulin).filter(
        models.Insulin.user_id == current_user.id,
        models.Insulin.injection_time >= start_utc,
        models.Insulin.injection_time <= end_utc
    ).all()

    total_records = len(records)
    total_units = sum(r.units for r in records)

    # Группируем по локальной дате
    days_dict = defaultdict(list)
    for r in records:
        # Если время без зоны, добавляем UTC
        if r.injection_time.tzinfo is None:
            dt = pytz.UTC.localize(r.injection_time)
        else:
            dt = r.injection_time
        local_date = dt.astimezone(local_tz).date()
        days_dict[local_date].append(r)

    days_with_data = len(days_dict)

    if days_with_data == 0:
        avg_units_per_day = 0.0
        avg_injections_per_day = 0.0
    else:
        avg_units_per_day = total_units / days_with_data
        avg_injections_per_day = total_records / days_with_data

    # Статистика по типам инсулина (с использованием UTC, но даты уже отфильтрованы)
    insulin_by_type = db.query(
        models.Insulin.insulin_type,
        func.count(models.Insulin.id).label('count'),
        func.sum(models.Insulin.units).label('total_units'),
        func.avg(models.Insulin.units).label('avg_units')
    ).filter(
        models.Insulin.user_id == current_user.id,
        models.Insulin.injection_time >= start_utc,
        models.Insulin.injection_time <= end_utc
    ).group_by(models.Insulin.insulin_type).all()

    # Формируем daily_stats
    daily_stats = []
    for day, injections in sorted(days_dict.items(), reverse=True)[:30]:
        daily_stats.append({
            "date": day.isoformat(),
            "count": len(injections),
            "total_units": round(sum(i.units for i in injections), 1),
            "injections": [
                {
                    "injection_time": i.injection_time,
                    "insulin_type": i.insulin_type,
                    "units": i.units,
                    "notes": i.notes
                } for i in injections
            ]
        })

    return {
        "period": f"{start_date_local} - {today_local}",
        "days": days,
        "total_records": total_records,
        "total_units": round(total_units, 1),
        "average_units_per_day": round(avg_units_per_day, 1),
        "average_injections_per_day": round(avg_injections_per_day, 1),
        "insulin_by_type": [
            {
                "type": record.insulin_type,
                "count": record.count,
                "total_units": round(record.total_units, 1),
                "average_units": round(record.avg_units, 1) if record.avg_units else 0
            } for record in insulin_by_type
        ],
        "daily_stats": daily_stats
    }



@router.get("/print/{period}")
async def print_insulin_statistics(
        period: str,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Сгенерировать HTML для печати статистики инсулина
    """
    from datetime import date, datetime, timedelta
    from sqlalchemy import func

    today = date.today()
    if period == "day":
        start_date = datetime.combine(today, datetime.min.time())
        end_date = datetime.combine(today, datetime.max.time())
        days = 1
        period_name = "за сегодня"
    elif period == "week":
        start_date = datetime.combine(today - timedelta(days=6), datetime.min.time())
        end_date = datetime.combine(today, datetime.max.time())
        days = 7
        period_name = "за 7 дней"
    elif period == "month":
        start_date = datetime.combine(today - timedelta(days=29), datetime.min.time())
        end_date = datetime.combine(today, datetime.max.time())
        days = 30
        period_name = "за 30 дней"
    else:
        raise HTTPException(status_code=400, detail="Неверный период")

    injections = db.query(models.Insulin).filter(
        models.Insulin.user_id == current_user.id,
        models.Insulin.injection_time >= start_date,
        models.Insulin.injection_time <= end_date
    ).order_by(models.Insulin.injection_time.desc()).all()

    stats_by_type = db.query(
        models.Insulin.insulin_type,
        func.count(models.Insulin.id).label('count'),
        func.sum(models.Insulin.units).label('total')
    ).filter(
        models.Insulin.user_id == current_user.id,
        models.Insulin.injection_time >= start_date,
        models.Insulin.injection_time <= end_date
    ).group_by(models.Insulin.insulin_type).all()

    total_units = sum(i.units for i in injections)
    total_injections = len(injections)

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Статистика инсулина {period_name}</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            h1 {{ color: #2c3e50; border-bottom: 2px solid #e74c3c; padding-bottom: 10px; }}
            .header {{ text-align: center; }}
            .stats-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 15px; margin: 20px 0; }}
            .stat-card {{ background: #f8f9fa; border-radius: 8px; padding: 15px; text-align: center; }}
            .stat-value {{ font-size: 24px; font-weight: bold; color: #c0392b; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th {{ background: #e74c3c; color: white; padding: 10px; }}
            td {{ padding: 10px; border-bottom: 1px solid #ddd; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>💉 Статистика инсулина</h1>
            <div>Период: {start_date.strftime('%d.%m.%Y')} - {end_date.strftime('%d.%m.%Y')}</div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value">{total_injections}</div>
                <div>Всего инъекций</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{total_units:.1f} ед</div>
                <div>Всего единиц</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{(total_units / days):.1f} ед</div>
                <div>В среднем/день</div>
            </div>
        </div>

        <h2>По типам инсулина:</h2>
        <table>
            <tr>
                <th>Тип</th>
                <th>Количество</th>
                <th>Всего единиц</th>
                <th>Средняя доза</th>
            </tr>
    """

    for stat in stats_by_type:
        avg = stat.total / stat.count if stat.count > 0 else 0
        html += f"""
            <tr>
                <td>{stat.insulin_type}</td>
                <td>{stat.count}</td>
                <td>{stat.total:.1f}</td>
                <td>{avg:.1f}</td>
            </tr>
        """

    html += f"""
        </table>

        <h2>Детальные записи:</h2>
        <table>
            <tr>
                <th>Дата</th>
                <th>Тип</th>
                <th>Доза (ед)</th>
                <th>Примечание</th>
            </tr>
    """

    for inj in injections:
        html += f"""
            <tr>
                <td>{inj.injection_time.strftime('%d.%m.%Y %H:%M')}</td>
                <td>{inj.insulin_type}</td>
                <td>{inj.units:.1f}</td>
                <td>{inj.notes or '-'}</td>
            </tr>
        """

    html += """
        </table>
        <div style="text-align: center; margin-top: 20px;">
            <button onclick="window.print()">🖨️ Печать</button>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html, status_code=200)