from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta
from app.database import get_db
from app import schemas, crud
from app.auth import authenticate_user, create_access_token, get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES
from app.email_service import email_service, create_email_token, verify_email_token
from app import models
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])



@router.post("/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    if not user.is_email_confirmed:
        raise HTTPException(status_code=403, detail="Подтвердите email перед входом. Проверьте почту.")
    access_token = create_access_token(data={"sub": user.email})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "birth_date": user.birth_date.isoformat() if user.birth_date else None,
            "diabetes_type": user.diabetes_type
        }
    }


@router.post("/login-json")
async def login_json(login_data: schemas.UserLogin, db: Session = Depends(get_db)):
    user = authenticate_user(db, login_data.email, login_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    if not user.is_email_confirmed:
        raise HTTPException(status_code=403, detail="Подтвердите email перед входом. Проверьте почту.")
    access_token = create_access_token(data={"sub": user.email})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "birth_date": user.birth_date.isoformat() if user.birth_date else None,
            "diabetes_type": user.diabetes_type
        }
    }


@router.get("/me", response_model=schemas.UserResponse)
async def read_users_me(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.post("/reset-password")
async def reset_password(
    email_data: schemas.PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    user = crud.get_user_by_email(db, email_data.email)
    if user:
        reset_token = create_email_token(email_data.email, token_type="reset")
        background_tasks.add_task(email_service.send_password_reset_email, email_data.email, reset_token)
        logger.info(f"Инструкция по сбросу пароля отправлена на {email_data.email}")
    else:
        logger.info(f"Запрос на сброс пароля для несуществующего email: {email_data.email}")
    return {"message": "Если email существует, инструкция по сбросу пароля отправлена на вашу почту."}


@router.get("/confirm-email")
async def confirm_email(token: str, db: Session = Depends(get_db)):
    email = verify_email_token(token, token_type="confirm")
    if not email:
        raise HTTPException(status_code=400, detail="Неверная или просроченная ссылка")
    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user.is_email_confirmed:
        return {"message": "Email уже подтверждён"}
    user.is_email_confirmed = True
    db.commit()
    return {"message": "Email успешно подтверждён! Теперь вы можете войти."}


@router.post("/resend-confirmation")
async def resend_confirmation(
    email_data: schemas.PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    user = crud.get_user_by_email(db, email_data.email)
    if not user or user.is_email_confirmed:
        return {"message": "Если email существует и не подтверждён, письмо отправлено"}
    confirm_token = create_email_token(user.email, token_type="confirm")
    background_tasks.add_task(email_service.send_confirm_email, user.email, confirm_token)
    return {"message": "Письмо подтверждения отправлено повторно"}