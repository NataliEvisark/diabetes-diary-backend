from passlib.context import CryptContext
import logging

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Проверяет, соответствует ли пароль хешу"""
    try:
        # Если пароль НЕ в формате bcrypt (старые записи), сравниваем напрямую
        if not hashed_password.startswith('$2b$'):
            return plain_password == hashed_password
        return pwd_context.verify(plain_password, hashed_password)
    except Exception as e:
        logger.error(f"Ошибка verify_password: {e}")
        return False

def get_password_hash(password: str) -> str:
    """Создает хеш пароля"""
    # Проверяем длину пароля в байтах (bcrypt ограничение 72 байта)
    password_bytes = password.encode('utf-8')
    if len(password_bytes) > 72:
        password_bytes = password_bytes[:72]
        password = password_bytes.decode('utf-8', errors='ignore')
    return pwd_context.hash(password)