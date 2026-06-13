from sqlalchemy import Column, Integer, String, Date, Float, ForeignKey, DateTime, Text, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String)
    birth_date = Column(Date)
    diabetes_type = Column(Integer)
    is_email_confirmed = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    glucose_records = relationship("Glucose", back_populates="user")
    meals = relationship("Meal", back_populates="user")
    insulin_records = relationship("Insulin", back_populates="user")
    glycemic_profiles = relationship("GlycemicProfile", back_populates="user")
    tablet_medications = relationship("TabletMedication", back_populates="user")


class Glucose(Base):
    __tablename__ = "glucose"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    value = Column(Float, nullable=False)
    measurement_type = Column(String)
    notes = Column(Text)
    date = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="glucose_records")



class Meal(Base):
    __tablename__ = "meals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text)
    carbohydrates = Column(Float)
    bread_units = Column(Float)
    calories = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="meals")


class Insulin(Base):
    __tablename__ = "insulin"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    insulin_type = Column(String)
    units = Column(Float, nullable=False)
    injection_time = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    notes = Column(Text)

    user = relationship("User", back_populates="insulin_records")

class GlycemicProfile(Base):
    __tablename__ = "glycemic_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    profile_date = Column(Date, nullable=False, server_default=func.current_date())
    morning_fasting = Column(Float)
    before_breakfast = Column(Float)
    after_breakfast = Column(Float)
    before_lunch = Column(Float)
    after_lunch = Column(Float)
    before_dinner = Column(Float)
    after_dinner = Column(Float)
    night_measurement = Column(Float)
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User", back_populates="glycemic_profiles")

class TabletMedication(Base):
        __tablename__ = "tablet_medications"

        id = Column(Integer, primary_key=True, index=True)
        user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
        name = Column(String, nullable=False)
        dosage = Column(String, nullable=False)
        time_taken = Column(String, nullable=False)
        notes = Column(Text, nullable=True)
        created_at = Column(DateTime(timezone=True), server_default=func.now())

        user = relationship("User", back_populates="tablet_medications")

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", backref="refresh_tokens")



