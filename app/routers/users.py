from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app import schemas, crud, models
from app.auth import get_current_user, logger

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=schemas.UserResponse)
async def read_current_user(
        current_user: models.User = Depends(get_current_user)
):
    """
    Получить информацию о текущем пользователе
    """
    return current_user


@router.put("/me", response_model=schemas.UserResponse)
async def update_current_user(
        user_update: schemas.UserBase,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Обновить информацию о текущем пользователе
    """
    # Обновляем поля
    for field, value in user_update.dict(exclude_unset=True).items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)

    return current_user


@router.get("/statistics")
async def get_user_statistics(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить общую статистику пользователя
    """
    return crud.get_user_statistics(db, user_id=current_user.id)


@router.get("/glucose/chart")
async def get_glucose_chart(
        days: int = 7,
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    """
    Получить график глюкозы
    """
    chart_data = crud.generate_glucose_chart(db, user_id=current_user.id, days=days)

    if not chart_data:
        return {"message": "Нет данных для построения графика"}

    return {"chart_url": chart_data}




@router.delete("/me")
async def delete_current_user(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db)
):
    try:
        user_id = current_user.id
        user_email = current_user.email
        logger.info(f"🔴 Запрос на удаление пользователя: {user_email} (ID: {user_id})")

        # 1. Сначала удаляем все refresh токены (важно!)
        tokens_deleted = db.query(models.RefreshToken).filter(
            models.RefreshToken.user_id == user_id
        ).delete()
        logger.info(f"  - Удалено refresh токенов: {tokens_deleted}")

        # 2. Теперь удаляем остальные данные
        glucose_deleted = db.query(models.Glucose).filter(
            models.Glucose.user_id == user_id
        ).delete()
        meals_deleted = db.query(models.Meal).filter(
            models.Meal.user_id == user_id
        ).delete()
        insulin_deleted = db.query(models.Insulin).filter(
            models.Insulin.user_id == user_id
        ).delete()
        profiles_deleted = db.query(models.GlycemicProfile).filter(
            models.GlycemicProfile.user_id == user_id
        ).delete()
        tablets_deleted = db.query(models.TabletMedication).filter(
            models.TabletMedication.user_id == user_id
        ).delete()
        # 3. Удаляем самого пользователя
        db.delete(current_user)
        db.commit()

        return {
            "success": True,
            "message": f"Аккаунт {user_email} полностью удалён",
            "deleted": {
                "refresh_tokens": tokens_deleted,
                "glucose": glucose_deleted,
                "meals": meals_deleted,
                "insulin": insulin_deleted,
                "glycemic_profiles": profiles_deleted,
                "tablets": tablets_deleted
            }
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка удаления: {e}")
        raise HTTPException(status_code=500, detail=str(e))
