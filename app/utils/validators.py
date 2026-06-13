import re
from datetime import datetime, date


def validate_email(email: str) -> tuple[bool, str]:
    """Валидация email"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

    if not email:
        return False, "Email обязателен"

    if not re.match(pattern, email):
        return False, "Неверный формат email"

    return True, "OK"


def validate_password(password: str) -> tuple[bool, list[str]]:
    """Валидация пароля"""
    errors = []

    if len(password) < 6:
        errors.append("Пароль должен содержать не менее 6 символов")

    if not any(c.isdigit() for c in password):
        errors.append("Пароль должен содержать хотя бы одну цифру")

    if not any(c.isalpha() for c in password):
        errors.append("Пароль должен содержать хотя бы одну букву")

    if not any(c.isupper() for c in password):
        errors.append("Пароль должен содержать хотя бы одну заглавную букву")

    if not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in password):
        errors.append("Пароль должен содержать хотя бы один специальный символ")

    return len(errors) == 0, errors


def validate_birth_date(birth_date: date) -> tuple[bool, str]:
    """Валидация даты рождения"""
    today = date.today()

    if birth_date > today:
        return False, "Дата рождения не может быть в будущем"

    age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))

    if age < 0:
        return False, "Неверная дата рождения"

    if age < 1:
        return False, "Пользователь должен быть старше 1 года"

    if age > 120:
        return False, "Проверьте дату рождения"

    return True, "OK"


def validate_glucose_value(value: float) -> tuple[bool, str]:
    """Валидация значения глюкозы"""
    if value <= 0:
        return False, "Значение глюкозы должно быть положительным"

    if value > 50:
        return False, "Значение глюкозы слишком высокое"

    return True, "OK"


def validate_insulin_units(units: float) -> tuple[bool, str]:
    """Валидация единиц инсулина"""
    if units <= 0:
        return False, "Количество единиц должно быть положительным"

    if units > 100:
        return False, "Количество единиц слишком высокое"

    return True, "OK"