from pydantic import BaseModel, Field, validator, ConfigDict
from datetime import datetime, date
from typing import Optional, List
import re


# ========== ПОЛЬЗОВАТЕЛИ ==========
class UserBase(BaseModel):
    email: str = Field(..., description="Email пользователя")
    full_name: Optional[str] = None
    birth_date: Optional[date] = None
    diabetes_type: Optional[int] = None

    @validator('email')
    def validate_email_format(cls, v):
        if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", v):
            raise ValueError("Неверный формат email")
        return v


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, description="Пароль минимум 6 символов")

    @validator('password')
    def validate_password_strength(cls, v):
        if len(v) < 6:
            raise ValueError("Пароль должен содержать минимум 6 символов")
        return v


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(UserBase):
    id: int
    created_at: datetime
    is_email_confirmed: bool
    model_config = ConfigDict(from_attributes=True)


# ========== ТОКЕН ==========
class Token(BaseModel):
    access_token: str
    token_type: str


# ========== ГЛЮКОЗА ==========
class GlucoseBase(BaseModel):
    value: float = Field(..., gt=0, le=50, description="Значение глюкозы от 0 до 50")
    measurement_type: Optional[str] = None
    notes: Optional[str] = None


class GlucoseCreate(GlucoseBase):
    pass


class GlucoseResponse(GlucoseBase):
    id: int
    user_id: int
    date: datetime
    model_config = ConfigDict(from_attributes=True)


# ========== ПРИЁМЫ ПИЩИ ==========
class MealBase(BaseModel):
    name: str
    description: Optional[str] = None
    carbohydrates: Optional[float] = None
    calories: Optional[float] = None
    bread_units: Optional[float] = None


class MealCreate(MealBase):
    @validator('bread_units', pre=True, always=True)
    def calculate_bread_units(cls, v, values):
        if v is not None:
            return v
        if 'carbohydrates' in values and values['carbohydrates'] is not None:
            return round(values['carbohydrates'] / 12, 2)
        return None


class MealResponse(MealBase):
    id: int
    user_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ========== ИНСУЛИН ==========
class InsulinBase(BaseModel):
    insulin_type: str
    units: float = Field(..., gt=0, description="Количество единиц инсулина")
    notes: Optional[str] = None
    injection_time: Optional[datetime] = None


class InsulinCreate(InsulinBase):
    pass


class InsulinResponse(InsulinBase):
    id: int
    user_id: int
    model_config = ConfigDict(from_attributes=True)


# ========== ОБЩАЯ СТАТИСТИКА ==========
class StatisticsResponse(BaseModel):
    avg_glucose: float
    min_glucose: float
    max_glucose: float
    glucose_measurements_count: int
    insulin_units_total: float
    meals_count: int


# ========== СБРОС ПАРОЛЯ ==========
class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=6)
    confirm_password: str = Field(..., min_length=6)


class PasswordChange(BaseModel):
    current_password: str = Field(..., min_length=6)
    new_password: str = Field(..., min_length=6)
    confirm_password: str = Field(..., min_length=6)


class EmailConfirm(BaseModel):
    token: str


# ========== ГЛИКЕМИЧЕСКИЙ ПРОФИЛЬ ==========
class GlycemicProfileBase(BaseModel):
    profile_date: Optional[date] = None
    morning_fasting: Optional[float] = Field(None, ge=0, le=50)
    before_breakfast: Optional[float] = Field(None, ge=0, le=50)
    after_breakfast: Optional[float] = Field(None, ge=0, le=50)
    before_lunch: Optional[float] = Field(None, ge=0, le=50)
    after_lunch: Optional[float] = Field(None, ge=0, le=50)
    before_dinner: Optional[float] = Field(None, ge=0, le=50)
    after_dinner: Optional[float] = Field(None, ge=0, le=50)
    night_measurement: Optional[float] = Field(None, ge=0, le=50, description="Ночной замер в 2:30")
    notes: Optional[str] = None


class GlycemicProfileCreate(GlycemicProfileBase):
    pass


class GlycemicProfileResponse(GlycemicProfileBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: Optional[datetime]
    model_config = ConfigDict(from_attributes=True)


class GlycemicProfileStatistics(BaseModel):
    total_profiles: int
    average_values: dict
    target_achievement: dict
    latest_profile: Optional[GlycemicProfileResponse]


# ========== ТАБЛЕТИРОВАННЫЕ ПРЕПАРАТЫ ==========
class TabletMedicationBase(BaseModel):
    name: str = Field(..., description="Название препарата")
    dosage: str = Field(..., description="Дозировка (например, 500 мг)")
    time_taken: str = Field(..., description="Время приема (например, 08:00)")
    notes: Optional[str] = None


class TabletMedicationCreate(TabletMedicationBase):
    pass


class TabletMedicationResponse(TabletMedicationBase):
    id: int
    user_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ========== СТАТИСТИКА ИНСУЛИНА (с заметками) ==========
class InsulinNote(BaseModel):
    injection_time: datetime
    insulin_type: str
    units: float
    notes: Optional[str] = None


class InsulinByType(BaseModel):
    type: str
    count: int
    total_units: float
    average_units: float


class InsulinInjection(BaseModel):
    injection_time: datetime
    insulin_type: str
    units: float
    notes: Optional[str] = None

class InsulinDailyStat(BaseModel):
    date: date
    count: int
    total_units: float
    injections: List[InsulinInjection]


class InsulinStatisticsResponse(BaseModel):
    period: str
    days: int
    total_records: int
    total_units: float
    average_units_per_day: float
    average_injections_per_day: float
    insulin_by_type: List[InsulinByType]
    daily_stats: List[InsulinDailyStat]
    recent_notes: List[InsulinNote] = []