from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from app.password_utils import verify_password, get_password_hash
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
import os
import logging

from app.database import get_db
from app import models, crud

logger = logging.getLogger(__name__)

# Настройки
SECRET_KEY = os.getenv("SECRET_KEY", "your-super-secret-key-change-this-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token", auto_error=False)

# ========== ФУНКЦИИ ДЛЯ JWT ТОКЕНОВ ==========

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

# ========== ФУНКЦИИ ДЛЯ АУТЕНТИФИКАЦИИ ПОЛЬЗОВАТЕЛЯ ==========

def authenticate_user(db: Session, email: str, password: str) -> Optional[models.User]:
    """Проверяет email и пароль пользователя"""
    logger.info(f"Аутентификация пользователя: {email}")

    user = crud.get_user_by_email(db, email)
    if not user:
        logger.warning(f"Пользователь {email} не найден")
        return None

    if verify_password(password, user.hashed_password):
        # Если пароль был в старом формате (не bcrypt), обновляем его
        if not user.hashed_password.startswith('$2b$'):
            logger.info(f"Обновляем хеш пароля для {email}")
            user.hashed_password = get_password_hash(password)
            db.commit()
            db.refresh(user)
        return user

    logger.warning(f"Неверный пароль для {email}")
    return None


async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Не удалось подтвердить учетные данные",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            raise credentials_exception
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = crud.get_user_by_email(db, email)
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(current_user: models.User = Depends(get_current_user)):
    return current_user