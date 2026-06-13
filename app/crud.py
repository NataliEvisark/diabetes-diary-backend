from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from datetime import datetime, date, timedelta
from app import models, schemas
import pandas as pd
from io import BytesIO
import matplotlib.pyplot as plt
import base64
import logging
import traceback
from app.password_utils import get_password_hash



# Создаем логгер для crud.py
logger = logging.getLogger(__name__)


# Пользователи

def create_user(db: Session, user: schemas.UserCreate):
    """Создание пользователя - УПРОЩЕННАЯ ВЕРСИЯ"""
    logger.info(f"CRUD: create_user for email: {user.email}")

    try:
        # Проверяем, существует ли пользователь
        db_user = db.query(models.User).filter(models.User.email == user.email).first()
        if db_user:
            raise ValueError("Пользователь с таким email уже существует")

        # Валидация email
        if "@" not in user.email or "." not in user.email:
            raise ValueError("Неверный формат email")

            # Проверяем длину пароля
        if len(user.password) < 6:
            raise ValueError("Пароль должен содержать не менее 6 символов")

            # Проверяем длину пароля в байтах (bcrypt ограничение 72 байта)
        password_bytes = user.password.encode('utf-8')
        if len(password_bytes) > 72:
            raise ValueError("Пароль слишком длинный. Максимальная длина - 72 байта.")


        hashed_password = get_password_hash(user.password)

       # Создаем пользователя
        db_user = models.User(
            email=user.email,
            hashed_password=hashed_password,
            full_name=user.full_name,
            birth_date=user.birth_date,
            diabetes_type=user.diabetes_type,
            is_email_confirmed = False
        )

        db.add(db_user)
        db.commit()
        db.refresh(db_user)

        logger.info(f"✓ Пользователь {user.email} успешно зарегистрирован")
        return db_user

    except ValueError as e:
        logger.warning(f"✗ ValueError in create_user: {str(e)}")
        db.rollback()
        raise
    except Exception as e:
        logger.error(f"✗ Exception in create_user: {str(e)}")
        logger.error(traceback.format_exc())
        db.rollback()
        raise ValueError(f"Ошибка при создании пользователя: {str(e)}")



def get_user_by_email(db: Session, email: str):
    """Получение пользователя по email"""
    return db.query(models.User).filter(models.User.email == email).first()


def get_user(db: Session, user_id: int):
    """Получение пользователя по ID"""
    return db.query(models.User).filter(models.User.id == user_id).first()


# Глюкоза
def add_glucose(db: Session, glucose: schemas.GlucoseCreate, user_id: int):
    db_glucose = models.Glucose(
        user_id=user_id,
        value=glucose.value,
        measurement_type=glucose.measurement_type,
        notes=glucose.notes
    )
    db.add(db_glucose)
    db.commit()
    db.refresh(db_glucose)
    return db_glucose


def get_glucose_records(db: Session, user_id: int, skip: int = 0, limit: int = 100):
    return db.query(models.Glucose) \
        .filter(models.Glucose.user_id == user_id) \
        .order_by(desc(models.Glucose.date)) \
        .offset(skip).limit(limit).all()


def get_glucose_by_period(db: Session, user_id: int, start_date: date, end_date: date):
    return db.query(models.Glucose) \
        .filter(
        models.Glucose.user_id == user_id,
        func.date(models.Glucose.date) >= start_date,
        func.date(models.Glucose.date) <= end_date
    ) \
        .order_by(models.Glucose.date) \
        .all()


def add_meal(db: Session, meal: schemas.MealCreate, user_id: int):
    # Если ХЕ не указаны, но есть углеводы - вычисляем
    bread_units = meal.bread_units
    if not bread_units and meal.carbohydrates:
        bread_units = round(meal.carbohydrates / 12, 2)

    db_meal = models.Meal(
        user_id=user_id,
        name=meal.name,
        description=meal.description,
        carbohydrates=meal.carbohydrates,
        bread_units=bread_units,
        calories=meal.calories
    )
    db.add(db_meal)
    db.commit()
    db.refresh(db_meal)
    return db_meal

def get_meals(db: Session, user_id: int, skip: int = 0, limit: int = 100):
    return db.query(models.Meal) \
        .filter(models.Meal.user_id == user_id) \
        .order_by(desc(models.Meal.created_at)) \
        .offset(skip).limit(limit).all()


# Инсулин
def add_insulin(db: Session, insulin: schemas.InsulinCreate, user_id: int):
    db_insulin = models.Insulin(
        user_id=user_id,
        insulin_type=insulin.insulin_type,
        units=insulin.units,
        injection_time=insulin.injection_time or datetime.now(),
        notes=insulin.notes
    )
    db.add(db_insulin)
    db.commit()
    db.refresh(db_insulin)
    return db_insulin


def get_insulin_records(db: Session, user_id: int, skip: int = 0, limit: int = 100):
    return db.query(models.Insulin) \
        .filter(models.Insulin.user_id == user_id) \
        .order_by(desc(models.Insulin.injection_time)) \
        .offset(skip).limit(limit).all()


# Аналитика и графики
def get_user_statistics(db: Session, user_id: int):

    # Статистика по глюкозе
    glucose_stats = db.query(
        func.avg(models.Glucose.value).label('avg'),
        func.min(models.Glucose.value).label('min'),
        func.max(models.Glucose.value).label('max'),
        func.count(models.Glucose.id).label('count')
    ).filter(models.Glucose.user_id == user_id).first()

    # Общее количество инсулина
    insulin_total = db.query(func.sum(models.Insulin.units)) \
                        .filter(models.Insulin.user_id == user_id) \
                        .scalar() or 0

    # Количество приемов пищи
    meals_count = db.query(func.count(models.Meal.id)) \
                      .filter(models.Meal.user_id == user_id) \
                      .scalar() or 0
        # статистику по гликемическому профилю
    glycemic_stats = get_glycemic_profile_statistics(db, user_id)
    return {
        "avg_glucose": round(float(glucose_stats.avg or 0), 1),
        "min_glucose": round(float(glucose_stats.min or 0), 1),
        "max_glucose": round(float(glucose_stats.max or 0), 1),
        "glucose_measurements_count": glucose_stats.count or 0,
        "insulin_units_total": round(float(insulin_total), 1),
        "meals_count": meals_count,
        "glycemic_profile": glycemic_stats
    }



def generate_glucose_chart(db: Session, user_id: int, days: int = 7):
    """Генерация графика глюкозы за указанное количество дней"""
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days)

    records = get_glucose_by_period(db, user_id, start_date.date(), end_date.date())

    if not records:
        return None

    # Подготовка данных
    df = pd.DataFrame([{
        'date': r.date,
        'value': r.value,
        'type': r.measurement_type or 'не указано'
    } for r in records])

    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date')

    # Создание графика
    plt.figure(figsize=(12, 6))

    # Разные цвета для разных типов измерений
    colors = {'до_еды': 'blue', 'после_еды_через_2_часа': 'red', 'после_еды': 'red','натощак': 'green', 'перед_сном': 'orange'}

    for measurement_type in df['type'].unique():
        subset = df[df['type'] == measurement_type]
        color = colors.get(measurement_type, 'gray')
        plt.plot(subset['date'], subset['value'],
                 marker='o', label=measurement_type, color=color, linewidth=2)

    # Добавляем горизонтальные линии для целевых значений
    plt.axhline(y=5.5, color='green', linestyle='--', alpha=0.5, label='Целевое (5.5)')
    plt.axhline(y=7.0, color='orange', linestyle='--', alpha=0.5, label='Повышенное (7.0)')
    plt.axhline(y=10.0, color='red', linestyle='--', alpha=0.5, label='Высокое (10.0)')

    plt.title(f'Уровень глюкозы за {days} дней')
    plt.xlabel('Дата и время')
    plt.ylabel('Глюкоза (ммоль/л)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.xticks(rotation=45)
    plt.tight_layout()

    # Сохранение в base64
    buffer = BytesIO()
    plt.savefig(buffer, format='png', dpi=100)
    buffer.seek(0)
    image_base64 = base64.b64encode(buffer.getvalue()).decode()
    plt.close()

    return f"data:image/png;base64,{image_base64}"


# ========== CRUD для Glycemic Profile ==========
def add_glycemic_profile(db: Session, profile: schemas.GlycemicProfileCreate, user_id: int):
    """Добавить гликемический профиль"""
    db_profile = models.GlycemicProfile(
        user_id=user_id,
        profile_date=profile.profile_date or date.today(),
        morning_fasting=profile.morning_fasting,
        before_breakfast=profile.before_breakfast,
        after_breakfast=profile.after_breakfast,
        before_lunch=profile.before_lunch,
        after_lunch=profile.after_lunch,
        before_dinner=profile.before_dinner,
        after_dinner=profile.after_dinner,
        night_measurement=profile.night_measurement,
        notes=profile.notes
    )
    db.add(db_profile)
    db.commit()
    db.refresh(db_profile)
    return db_profile


def update_glycemic_profile(db: Session, profile_id: int, user_id: int, profile_update: schemas.GlycemicProfileCreate):
    """Обновить существующий гликемический профиль"""
    db_profile = db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.id == profile_id,
        models.GlycemicProfile.user_id == user_id
    ).first()

    if not db_profile:
        return None

    for field, value in profile_update.dict(exclude_unset=True).items():
        setattr(db_profile, field, value)

    db.commit()
    db.refresh(db_profile)
    return db_profile


def get_glycemic_profiles(db: Session, user_id: int, limit: int = 30):
    """Получить гликемические профили"""
    return db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.user_id == user_id
    ).order_by(desc(models.GlycemicProfile.profile_date)).limit(limit).all()


def get_glycemic_profile_by_date(db: Session, user_id: int, profile_date: date):
    """Получить профиль за конкретную дату"""
    return db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.user_id == user_id,
        models.GlycemicProfile.profile_date == profile_date
    ).first()


def get_glycemic_profile_statistics(db: Session, user_id: int):
    """Статистика по гликемическому профилю"""
    profiles = db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.user_id == user_id
    ).order_by(desc(models.GlycemicProfile.profile_date)).all()

    if not profiles:
        return {
            "total_profiles": 0,
            "average_values": {},
            "target_achievement": {},
            "latest_profile": None
        }

    # Целевые значения глюкозы (в ммоль/л)
    targets = {
        "morning_fasting": (4.0, 5.5),
        "before_breakfast": (4.0, 6.0),
        "after_breakfast": (5.0, 8.0),
        "before_lunch": (4.0, 6.0),
        "after_lunch": (5.0, 8.0),
        "before_dinner": (4.0, 6.0),
        "after_dinner": (5.0, 8.0),
        "night_measurement": (4.0, 7.0)
    }

    # Расчёт средних значений и процента попаданий в цель
    measurement_types = ["morning_fasting", "before_breakfast", "after_breakfast",
                         "before_lunch", "after_lunch", "before_dinner", "after_dinner",
                         "night_measurement"]

    avg_values = {}
    target_achievement = {}

    for mtype in measurement_types:
        values = [getattr(p, mtype) for p in profiles if getattr(p, mtype) is not None]
        if values:
            avg_values[mtype] = round(sum(values) / len(values), 1)

            # Процент попаданий в цель
            if mtype in targets:
                low, high = targets[mtype]
                in_target = sum(1 for v in values if low <= v <= high)
                target_achievement[mtype] = round((in_target / len(values)) * 100, 1)
            else:
                target_achievement[mtype] = 0
        else:
            avg_values[mtype] = 0
            target_achievement[mtype] = 0

    return {
        "total_profiles": len(profiles),
        "average_values": avg_values,
        "target_achievement": target_achievement,
        "latest_profile": profiles[0] if profiles else None
    }


# Функция для ночного будильника
def get_pending_night_measurement(db: Session, user_id: int):
    """Проверить, нужен ли ночной замер"""
    today = date.today()
    profile = db.query(models.GlycemicProfile).filter(
        models.GlycemicProfile.user_id == user_id,
        models.GlycemicProfile.profile_date == today
    ).first()

    # Если профиля нет или ночной замер не заполнен
    if not profile or profile.night_measurement is None:
        return {"requires_night_measurement": True, "profile_id": profile.id if profile else None}

    return {"requires_night_measurement": False}
# ========== CRUD для TableMedication ==========
def add_tablet_medication(db: Session, medication: schemas.TabletMedicationCreate, user_id: int):
    db_med = models.TabletMedication(
        user_id=user_id,
        name=medication.name,
        dosage=medication.dosage,
        time_taken=medication.time_taken,
        notes=medication.notes
    )
    db.add(db_med)
    db.commit()
    db.refresh(db_med)
    return db_med

def get_tablet_medications(db: Session, user_id: int, skip: int = 0, limit: int = 100):
    return db.query(models.TabletMedication)\
        .filter(models.TabletMedication.user_id == user_id)\
        .order_by(models.TabletMedication.created_at.desc())\
        .offset(skip).limit(limit).all()

def delete_tablet_medication(db: Session, med_id: int, user_id: int):
    med = db.query(models.TabletMedication).filter(
        models.TabletMedication.id == med_id,
        models.TabletMedication.user_id == user_id
    ).first()
    if med:
        db.delete(med)
        db.commit()
    return med
# ========== CRUD для REFRESH TOKENS ==========

def create_refresh_token(db: Session, user_id: int, token: str, expires_at: datetime):
    db_token = models.RefreshToken(
        user_id=user_id,
        token=token,
        expires_at=expires_at
    )
    db.add(db_token)
    db.commit()
    db.refresh(db_token)
    return db_token

def get_refresh_token(db: Session, token: str):
    return db.query(models.RefreshToken).filter(
        models.RefreshToken.token == token,
        models.RefreshToken.revoked == False,
        models.RefreshToken.expires_at > datetime.utcnow()
    ).first()

def revoke_refresh_token(db: Session, token: str):
    db_token = db.query(models.RefreshToken).filter(models.RefreshToken.token == token).first()
    if db_token:
        db_token.revoked = True
        db.commit()

def revoke_all_user_refresh_tokens(db: Session, user_id: int):
    db.query(models.RefreshToken).filter(
        models.RefreshToken.user_id == user_id,
        models.RefreshToken.revoked == False
    ).update({"revoked": True})
    db.commit()