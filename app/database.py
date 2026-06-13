from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
import sys
import time
import os


# DATABASE_URL = "postgresql://diabetes_user:Admin@localhost:5432/diabetes_db"
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://diabetes_user:Admin@localhost:5432/diabetes_db")
print("\n" + "=" * 60)
print("DATABASE INITIALIZATION")
print("=" * 60)

try:
    engine = create_engine(
        DATABASE_URL,
        echo=True,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"connect_timeout": 10}
    )

    print("\n🔧 Testing database connection...")
    start_time = time.time()

    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1 as test"))
        test_result = result.scalar()
        elapsed = time.time() - start_time
        print(f"✅ Basic connection test: {test_result}")
        print(f"✅ Connection time: {elapsed:.2f} seconds")
        result = conn.execute(text("SELECT current_user, current_database()"))
        user_info = result.fetchone()
        print(f"✅ Current user: {user_info[0]}")
        print(f"✅ Current database: {user_info[1]}")

    print("\n" + "✅" * 20)
    print("✅ DATABASE CONNECTION SUCCESSFUL!")
    print("✅" * 20)

except Exception as e:
    print(f"\n❌ ERROR: {e}")
    sys.exit(1)

Base = declarative_base()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

print("\n" + "=" * 60)
print("DATABASE ENGINE CREATED SUCCESSFULLY")
print("=" * 60 + "\n")