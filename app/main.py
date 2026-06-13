from datetime import timedelta, datetime
from jose import jwt, JWTError
from typing import List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, Depends, HTTPException, Request, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
import logging
import time
import uuid
from fastapi import BackgroundTasks
from app.email_service import email_service, create_email_token
from app import crud, models, schemas
from app.auth import (
    authenticate_user,
    create_access_token,
    create_refresh_token as create_refresh_jwt,
    get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS,
    SECRET_KEY,
    ALGORITHM
)
from app.database import get_db, Base, engine
from app.routers import glucose, meals, insulin, users, glycemic_profile, tablet_medications, auth
from app.password_utils import get_password_hash
from app.email_service import verify_email_token

# Создаём таблицы
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Diabetes Diary API", version="1.0.0", docs_url="/docs", redoc_url="/redoc")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Подключаем роутеры
app.include_router(glycemic_profile.router)
app.include_router(tablet_medications.router)
app.include_router(glucose.router)
app.include_router(meals.router)
app.include_router(insulin.router)
app.include_router(users.router)
app.include_router(auth.router)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    start_time = time.time()
    logger.info(f"[{request_id}] {request.method} {request.url.path}")
    response = await call_next(request)
    process_time = time.time() - start_time
    logger.info(f"[{request_id}] Completed in {process_time:.3f}s - Status: {response.status_code}")
    return response


class RefreshRequest(BaseModel):
    refresh_token: str


# ========== АУТЕНТИФИКАЦИЯ (эндпоинты вне роутера auth) ==========
@app.post("/register")
async def register_user(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        data = await request.json()
        email = data.get("email", "").strip()
        password = data.get("password", "").strip()
        full_name = data.get("full_name", "").strip()
        birth_date_str = data.get("birth_date")
        diabetes_type = data.get("diabetes_type", 1)

        if not email or not password:
            raise HTTPException(status_code=400, detail="Email and password are required")

        user_create = schemas.UserCreate(
            email=email,
            password=password,
            full_name=full_name,
            birth_date=birth_date_str,
            diabetes_type=diabetes_type
        )
        user = crud.create_user(db=db, user=user_create)

        # Отправка письма подтверждения
        confirm_token = create_email_token(user.email, token_type="confirm")
        background_tasks.add_task(email_service.send_confirm_email, user.email, confirm_token)

        logger.info(f"✅ User registered: {user.id} - {user.email}")
        return {
            "success": True,
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "message": "User registered successfully. Confirmation email sent."
        }
    except HTTPException:
        raise
    except ValueError as e:
        # Пользователь с таким email уже существует
        logger.warning(f"Registration failed: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Registration error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.post("/token")
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    if not user.is_email_confirmed:
        raise HTTPException(status_code=403, detail="Подтвердите email перед входом. Проверьте почту.")
    access_token = create_access_token(data={"sub": user.email})
    refresh_token = create_refresh_jwt(data={"sub": user.email})
    expires = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    crud.create_refresh_token(db, user.id, refresh_token, expires)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user_id": user.id,
        "email": user.email,
        "full_name": user.full_name
    }


@app.post("/auth/login")
async def login_json(request: Request, db: Session = Depends(get_db)):
    try:
        data = await request.json()
        email = data.get("email")
        password = data.get("password")
        if not email or not password:
            raise HTTPException(status_code=400, detail="Email and password are required")
        user = authenticate_user(db, email, password)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        if not user.is_email_confirmed:
            raise HTTPException(status_code=403, detail="Подтвердите email перед входом. Проверьте почту.")
        access_token = create_access_token(data={"sub": user.email})
        refresh_token = create_refresh_jwt(data={"sub": user.email})
        expires = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        crud.create_refresh_token(db, user.id, refresh_token, expires)
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "birth_date": user.birth_date.isoformat() if user.birth_date else None,
                "diabetes_type": user.diabetes_type
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/auth/refresh")
async def refresh_access_token(req: RefreshRequest, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(req.refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        token_type = payload.get("type")
        if email is None or token_type != "refresh":
            raise HTTPException(401, "Invalid refresh token")
    except JWTError:
        raise HTTPException(401, "Invalid refresh token")
    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(401, "User not found")
    db_token = crud.get_refresh_token(db, req.refresh_token)
    if not db_token:
        raise HTTPException(401, "Refresh token revoked or expired")
    new_access_token = create_access_token(data={"sub": user.email})
    return {"access_token": new_access_token, "token_type": "bearer"}


# ========== ПОЛЬЗОВАТЕЛИ ==========
@app.get("/me")
async def get_current_user_info(current_user: models.User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "birth_date": current_user.birth_date.isoformat() if current_user.birth_date else None,
        "diabetes_type": current_user.diabetes_type,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None
    }


@app.get("/welcome")
async def welcome_message(current_user: models.User = Depends(get_current_user)):
    name = current_user.full_name or current_user.email.split('@')[0]
    return {
        "message": f"Добро пожаловать, {name}!",
        "user": {
            "id": current_user.id,
            "email": current_user.email,
            "full_name": current_user.full_name,
            "diabetes_type": current_user.diabetes_type
        }
    }


# ========== СТРАНИЦА ДЛЯ СБРОСА ПАРОЛЯ ==========
@app.get("/reset-password", response_class=HTMLResponse)
async def reset_password_form(token: str):
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=yes">
        <title>Сброс пароля</title>
        <style>
            * {{
                box-sizing: border-box;
            }}
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                background: #f5f5f5;
                margin: 0;
                padding: 20px;
                display: flex;
                justify-content: center;
                align-items: center;
                min-height: 100vh;
            }}
            .container {{
                background: white;
                border-radius: 16px;
                padding: 24px 20px 32px;
                box-shadow: 0 4px 12px rgba(0,0,0,0.1);
                width: 100%;
                max-width: 400px;
            }}
            h2 {{
                color: #333;
                text-align: center;
                margin-bottom: 24px;
                font-size: 24px;
            }}
            input {{
                width: 100%;
                padding: 14px 16px;
                font-size: 18px;
                border: 1px solid #ccc;
                border-radius: 12px;
                margin-bottom: 20px;
                font-family: inherit;
                transition: border-color 0.2s;
            }}
            input:focus {{
                outline: none;
                border-color: #6200EE;
                box-shadow: 0 0 0 2px rgba(98,0,238,0.2);
            }}
            button {{
                width: 100%;
                background-color: #6200EE;
                color: white;
                border: none;
                border-radius: 12px;
                padding: 14px;
                font-size: 18px;
                font-weight: 600;
                cursor: pointer;
                transition: background 0.2s;
            }}
            button:hover {{
                background-color: #4a00b5;
            }}
            .note {{
                text-align: center;
                font-size: 14px;
                color: #777;
                margin-top: 20px;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <h2>Сброс пароля</h2>
            <form method="post" action="/reset-password">
                <input type="hidden" name="token" value="{token}">
                <input type="password" name="new_password" placeholder="Новый пароль" required autofocus>
                <button type="submit">Сохранить пароль</button>
                <div class="note">Пароль должен содержать не менее 6 символов</div>
            </form>
        </div>
    </body>
    </html>
    """)


@app.post("/reset-password")
async def reset_password_confirm(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    token = form.get("token")
    new_password = form.get("new_password")
    if not token or not new_password:
        return HTMLResponse("Не хватает данных", status_code=400)
    email = verify_email_token(token, token_type="reset")
    if not email:
        return HTMLResponse("""
        <!DOCTYPE html>
        <html>
        <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Ошибка</title>
        <style>body{font-family:sans-serif;text-align:center;padding:40px;}</style>
        </head>
        <body><h2>❌ Ссылка недействительна или истекла</h2><p>Запросите сброс пароля заново.</p></body></html>
        """, status_code=400)
    user = crud.get_user_by_email(db, email)
    if not user:
        return HTMLResponse("<h2>❌ Пользователь не найден</h2>", status_code=404)
    user.hashed_password = get_password_hash(new_password)
    db.commit()
    return HTMLResponse("""
    <!DOCTYPE html>
    <html>
    <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Успех</title>
    <style>body{font-family:sans-serif;text-align:center;padding:40px;}</style>
    </head>
    <body><h2>✅ Пароль успешно изменён!</h2><p>Теперь вы можете войти в приложение.</p></body></html>
    """)

# ========== СТРАНИЦА ПОДТВЕРЖДЕНИЯ EMAIL (опционально) ==========
@app.get("/confirm-email", response_class=HTMLResponse)
async def confirm_email_page(token: str, db: Session = Depends(get_db)):
    email = verify_email_token(token, token_type="confirm")
    if not email:
        return HTMLResponse("""
        <!DOCTYPE html>
        <html>
        <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Ошибка</title>
        <style>
            *{box-sizing:border-box}
            body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f5f5f5;margin:0;padding:20px;display:flex;justify-content:center;align-items:center;min-height:100vh}
            .container{background:white;border-radius:16px;padding:24px 20px 32px;box-shadow:0 4px 12px rgba(0,0,0,0.1);width:100%;max-width:400px;text-align:center}
            h2{color:#d32f2f;margin-bottom:16px}
            p{color:#666}
        </style>
        </head>
        <body><div class="container"><h2>❌ Неверная или просроченная ссылка</h2><p>Запросите подтверждение email заново.</p></div></body></html>
        """)
    user = crud.get_user_by_email(db, email)
    if not user:
        return HTMLResponse("""
        <!DOCTYPE html>
        <html>
        <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Ошибка</title>
        <style>
            *{box-sizing:border-box}
            body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f5f5f5;margin:0;padding:20px;display:flex;justify-content:center;align-items:center;min-height:100vh}
            .container{background:white;border-radius:16px;padding:24px 20px 32px;box-shadow:0 4px 12px rgba(0,0,0,0.1);width:100%;max-width:400px;text-align:center}
            h2{color:#d32f2f;margin-bottom:16px}
            p{color:#666}
        </style>
        </head>
        <body><div class="container"><h2>❌ Пользователь не найден</h2><p>Зарегистрируйтесь или проверьте email.</p></div></body></html>
        """, status_code=404)
    if user.is_email_confirmed:
        return HTMLResponse("""
        <!DOCTYPE html>
        <html>
        <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Уже подтверждён</title>
        <style>
            *{box-sizing:border-box}
            body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f5f5f5;margin:0;padding:20px;display:flex;justify-content:center;align-items:center;min-height:100vh}
            .container{background:white;border-radius:16px;padding:24px 20px 32px;box-shadow:0 4px 12px rgba(0,0,0,0.1);width:100%;max-width:400px;text-align:center}
            h2{color:#ff9800;margin-bottom:16px}
            p{color:#666}
        </style>
        </head>
        <body><div class="container"><h2>ℹ️ Email уже подтверждён</h2><p>Вы можете войти в приложение.</p></div></body></html>
        """)
    user.is_email_confirmed = True
    db.commit()
    return HTMLResponse("""
    <!DOCTYPE html>
    <html>
    <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Успех</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f5f5f5;margin:0;padding:20px;display:flex;justify-content:center;align-items:center;min-height:100vh}
        .container{background:white;border-radius:16px;padding:24px 20px 32px;box-shadow:0 4px 12px rgba(0,0,0,0.1);width:100%;max-width:400px;text-align:center}
        h2{color:#4caf50;margin-bottom:16px}
        p{color:#666}
    </style>
    </head>
    <body><div class="container"><h2>✅ Email успешно подтверждён!</h2><p>Теперь вы можете войти в приложение.</p></div></body></html>
    """)


    # ========== СИСТЕМНЫЕ ЭНДПОИНТЫ ==========
    @app.get("/")
    async def root():
        return {
            "message": "Diabetes Diary API",
            "version": "1.0.0",
            "status": "running",
            "endpoints": {
                "auth": {"register": "POST /register", "login": "POST /token", "current_user": "GET /me"},
                "glucose": {"add": "POST /glucose", "get_all": "GET /glucose", "statistics": "GET /glucose/statistics/summary"},
                "meals": {"add": "POST /meals", "get_all": "GET /meals", "statistics": "GET /meals/statistics/summary"},
                "insulin": {"add": "POST /insulin", "get_all": "GET /insulin", "statistics": "GET /insulin/statistics/summary"},
                "users": {"statistics": "GET /users/statistics", "chart": "GET /users/glucose/chart"},
                "system": {"health": "GET /health", "test_db": "GET /test-db", "docs": "GET /docs"}
            }
        }


    @app.get("/health")
    async def health_check(db: Session = Depends(get_db)):
        try:
            db.execute("SELECT 1")
            return {"status": "healthy", "database": "connected", "timestamp": time.time()}
        except Exception as e:
            return {"status": "unhealthy", "database": "disconnected", "error": str(e)}


    @app.get("/test-db")
    async def test_db(db: Session = Depends(get_db)):
        try:
            users_count = db.query(models.User).count()
            glucose_count = db.query(models.Glucose).count()
            meals_count = db.query(models.Meal).count()
            insulin_count = db.query(models.Insulin).count()
            return {"status": "connected", "tables": {"users": users_count, "glucose": glucose_count, "meals": meals_count, "insulin": insulin_count}}
        except Exception as e:
            return {"status": "error", "error": str(e)}


    if __name__ == "__main__":
        import uvicorn
        uvicorn.run(app, host="0.0.0.0", port=8000)
















