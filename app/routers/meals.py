from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, datetime, timedelta

from starlette.responses import HTMLResponse

from app.database import get_db
from app import schemas, crud, models
from app.auth import get_current_user

router = APIRouter(prefix="/meals", tags=["meals"])


@router.post("/", response_model=schemas.MealResponse)
async def create_meal(
        meal: schemas.MealCreate,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Добавить запись о приеме пищи
    """
    try:
        return crud.add_meal(db=db, meal=meal, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=List[schemas.MealResponse])
async def get_meals(
        skip: int = Query(0, ge=0, description="Пропустить первые N записей"),
        limit: int = Query(100, ge=1, le=1000, description="Количество записей"),
        date_filter: Optional[date] = Query(None, description="Фильтр по дате (YYYY-MM-DD)"),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить историю приемов пищи
    """
    # Если указана дата, фильтруем по ней
    if date_filter:
        meals = db.query(models.Meal).filter(
            models.Meal.user_id == current_user.id,
            models.Meal.created_at >= datetime.combine(date_filter, datetime.min.time()),
            models.Meal.created_at <= datetime.combine(date_filter, datetime.max.time())
        ).order_by(models.Meal.created_at.desc()).offset(skip).limit(limit).all()
    else:
        meals = crud.get_meals(
            db=db,
            user_id=current_user.id,
            skip=skip,
            limit=limit
        )

    return meals


@router.get("/today", response_model=List[schemas.MealResponse])
async def get_today_meals(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить приемы пищи за сегодня
    """
    today = date.today()
    meals = db.query(models.Meal).filter(
        models.Meal.user_id == current_user.id,
        models.Meal.created_at >= datetime.combine(today, datetime.min.time()),
        models.Meal.created_at <= datetime.combine(today, datetime.max.time())
    ).order_by(models.Meal.created_at.desc()).all()

    return meals


@router.get("/{meal_id}", response_model=schemas.MealResponse)
async def get_meal_by_id(
        meal_id: int,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить конкретный прием пищи по ID
    """
    meal = db.query(models.Meal).filter(
        models.Meal.id == meal_id,
        models.Meal.user_id == current_user.id
    ).first()

    if not meal:
        raise HTTPException(status_code=404, detail="Прием пищи не найден")

    return meal


@router.delete("/{meal_id}")
async def delete_meal(
        meal_id: int,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Удалить запись о приеме пищи
    """
    meal = db.query(models.Meal).filter(
        models.Meal.id == meal_id,
        models.Meal.user_id == current_user.id
    ).first()

    if not meal:
        raise HTTPException(status_code=404, detail="Прием пищи не найден")

    db.delete(meal)
    db.commit()

    return {"message": "Прием пищи удален", "id": meal_id}


@router.get("/statistics/summary")
async def get_meals_statistics(
        days: int = Query(7, ge=1, le=30, description="Количество дней для анализа"),
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    today = date.today()
    start_date = datetime.combine(today - timedelta(days=days - 1), datetime.min.time())
    end_date = datetime.combine(today, datetime.max.time())

    # Получаем все записи за период
    meals = db.query(models.Meal).filter(
        models.Meal.user_id == current_user.id,
        models.Meal.created_at >= start_date,
        models.Meal.created_at <= end_date
    ).all()

    if not meals:
        return {
            "period": f"{start_date.date()} - {end_date.date()}",
            "days": days,
            "total_meals": 0,
            "average_per_day": 0,
            "average_carbohydrates": 0,
            "average_bread_units": 0,
            "total_calories": 0,
            "average_calories_per_day": 0
        }

    total_meals = len(meals)
    total_carbs = sum(m.carbohydrates or 0 for m in meals)
    total_bread_units = sum(m.bread_units or 0 for m in meals)
    total_calories = sum(m.calories or 0 for m in meals)

    # Количество уникальных дней в выборке
    unique_days = set(m.created_at.date() for m in meals)
    days_count = len(unique_days)

    # Средние значения **в день** (а не на приём пищи)
    avg_carbs_per_day = total_carbs / days_count if days_count > 0 else 0
    avg_bread_units_per_day = total_bread_units / days_count if days_count > 0 else 0
    avg_calories_per_day = total_calories / days_count if days_count > 0 else 0

    return {
        "period": f"{start_date.date()} - {end_date.date()}",
        "days": days,
        "total_meals": total_meals,
        "average_per_day": round(total_meals / days, 1),
        "average_carbohydrates": round(avg_carbs_per_day, 1),
        "average_bread_units": round(avg_bread_units_per_day, 2),  # ← вот это поле должно быть правильным
        "total_calories": round(total_calories, 0),
        "average_calories_per_day": round(avg_calories_per_day, 0)
    }

@router.get("/print/{period}")
async def print_meals_statistics(
        period: str,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Сгенерировать HTML для печати статистики питания за период (day, week, month)
    """
    from datetime import date, datetime, timedelta

    # Определяем период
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

    # Получаем данные
    from sqlalchemy import func

    meals = db.query(models.Meal).filter(
        models.Meal.user_id == current_user.id,
        models.Meal.created_at >= start_date,
        models.Meal.created_at <= end_date
    ).order_by(models.Meal.created_at.desc()).all()

    # Статистика
    total_meals = len(meals)
    total_carbs = sum(m.carbohydrates or 0 for m in meals)
    total_bu = sum(m.bread_units or 0 for m in meals)
    total_calories = sum(m.calories or 0 for m in meals)

    avg_carbs = total_carbs / days if days > 0 else 0
    avg_bu = total_bu / days if days > 0 else 0
    avg_calories = total_calories / days if days > 0 else 0

    # Генерируем HTML
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Дневник питания - {period_name}</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            h1 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
            h2 {{ color: #34495e; margin-top: 20px; }}
            .header {{ text-align: center; margin-bottom: 30px; }}
            .header h1 {{ border-bottom: none; }}
            .date {{ color: #7f8c8d; font-size: 14px; }}
            .stats-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin: 20px 0; }}
            .stat-card {{ background: #f8f9fa; border-radius: 8px; padding: 15px; text-align: center; }}
            .stat-value {{ font-size: 24px; font-weight: bold; color: #2980b9; }}
            .stat-label {{ font-size: 14px; color: #7f8c8d; margin-top: 5px; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th {{ background: #3498db; color: white; padding: 10px; text-align: left; }}
            td {{ padding: 10px; border-bottom: 1px solid #ddd; }}
            tr:hover {{ background: #f5f5f5; }}
            .footer {{ margin-top: 30px; text-align: center; color: #7f8c8d; font-size: 12px; }}
            @media print {{
                .no-print {{ display: none; }}
                body {{ margin: 0; }}
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>🍽️ Дневник питания</h1>
            <div class="date">Период: {start_date.strftime('%d.%m.%Y')} - {end_date.strftime('%d.%m.%Y')}</div>
            <div class="date">Сформировано: {datetime.now().strftime('%d.%m.%Y %H:%M')}</div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value">{total_meals}</div>
                <div class="stat-label">Всего приемов пищи</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{total_carbs:.1f} г</div>
                <div class="stat-label">Всего углеводов</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{total_bu:.2f} ХЕ</div>
                <div class="stat-label">Всего хлебных единиц</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{total_calories:.0f} ккал</div>
                <div class="stat-label">Всего калорий</div>
            </div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value">{avg_carbs:.1f} г</div>
                <div class="stat-label">Среднее углеводов/день</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{avg_bu:.2f} ХЕ</div>
                <div class="stat-label">Среднее ХЕ/день</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{avg_calories:.0f} ккал</div>
                <div class="stat-label">Среднее калорий/день</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{total_meals / days:.1f}</div>
                <div class="stat-label">Приемов пищи/день</div>
            </div>
        </div>

        <h2>📋 Детальная информация</h2>
        <table>
            <thead>
                <tr>
                    <th>Дата</th>
                    <th>Прием пищи</th>
                    <th>Углеводы (г)</th>
                    <th>ХЕ</th>
                    <th>Калории</th>
                    <th>Описание</th>
                </tr>
            </thead>
            <tbody>
    """

    for meal in meals:
        html += f"""
                <tr>
                    <td>{meal.created_at.strftime('%d.%m.%Y %H:%M')}</td>
                    <td>{meal.meal_type or '-'}</td>
                    <td>{meal.carbohydrates or 0:.1f}</td>
                    <td>{meal.bread_units or 0:.2f}</td>
                    <td>{meal.calories or 0:.0f}</td>
                    <td>{meal.notes or '-'}</td>
                </tr>
        """

    html += f"""
            </tbody>
        </table>

        <div class="footer">
            <p>Diabetes Diary App - Данные пациента: {current_user.full_name or current_user.email}</p>
            <button class="no-print" onclick="window.print()">🖨️ Печать</button>
        </div>

        <script>
            // Автоматически открыть диалог печати при загрузке страницы (опционально)
            // window.onload = function() {{ window.print(); }}
        </script>
    </body>
    </html>
    """

    return HTMLResponse(content=html, status_code=200)
