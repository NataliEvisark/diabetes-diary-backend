import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from jose import jwt, JWTError
import logging

load_dotenv()

# Настройки SMTP
SMTP_SERVER = os.getenv("MAIL_SERVER", "smtp.yandex.ru")
SMTP_PORT = int(os.getenv("MAIL_PORT", 465))
EMAIL_USER = os.getenv("MAIL_USERNAME")
EMAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
MAIL_FROM = os.getenv("MAIL_FROM")
USE_SSL = os.getenv("MAIL_SSL_TLS", "True") == "True"
USE_TLS = os.getenv("MAIL_STARTTLS", "False") == "True"
BASE_URL = os.getenv("FRONTEND_URL", "http://localhost:8000")
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EmailService:
    def send_email(self, to_email: str, subject: str, html_content: str) -> bool:
        if not EMAIL_USER or not EMAIL_PASSWORD:
            logger.error("SMTP не настроен")
            return False

        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = f"Diabetes Diary <{MAIL_FROM}>"
        msg['To'] = to_email
        msg.attach(MIMEText(html_content, 'html'))

        try:
            if USE_SSL:
                server = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT)
            else:
                server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
                if USE_TLS:
                    server.starttls()
            server.login(EMAIL_USER, EMAIL_PASSWORD)
            server.send_message(msg)
            server.quit()
            logger.info(f"✓ Email отправлен на {to_email}")
            return True
        except Exception as e:
            logger.error(f"✗ Ошибка: {e}")
            return False

    def send_password_reset_email(self, to_email: str, reset_token: str):
        reset_url = f"{BASE_URL}/reset-password?token={reset_token}"
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Сброс пароля</title>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    line-height: 1.6;
                    color: #333;
                    margin: 0;
                    padding: 20px;
                    background-color: #f4f4f4;
                }}
                .container {{
                    max-width: 600px;
                    margin: 0 auto;
                    background: #ffffff;
                    border-radius: 10px;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                    overflow: hidden;
                }}
                .header {{
                    background-color: #6200EE;
                    padding: 20px;
                    text-align: center;
                }}
                .header h1 {{
                    color: white;
                    margin: 0;
                    font-size: 24px;
                }}
                .content {{
                    padding: 30px 20px;
                }}
                .button {{
                    display: inline-block;
                    background-color: #6200EE;
                    color: white;
                    text-decoration: none;
                    padding: 12px 24px;
                    border-radius: 8px;
                    font-weight: bold;
                    margin: 20px 0;
                }}
                .footer {{
                    background-color: #f8f9fa;
                    padding: 15px;
                    text-align: center;
                    font-size: 12px;
                    color: #777;
                    border-top: 1px solid #eee;
                }}
                .warning {{
                    color: #ff9800;
                    font-weight: bold;
                    margin: 15px 0;
                }}
                @media only screen and (max-width: 600px) {{
                    .content {{
                        padding: 20px 15px;
                    }}
                    .button {{
                        display: block;
                        text-align: center;
                    }}
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Сброс пароля</h1>
                </div>
                <div class="content">
                    <p>Здравствуйте!</p>
                    <p>Мы получили запрос на сброс пароля для вашей учётной записи в приложении <strong>«Дневник диабетика»</strong>.</p>
                    <p>Для установки нового пароля нажмите на кнопку ниже:</p>
                    <div style="text-align: center;">
                        <a href="{reset_url}" class="button">Сбросить пароль</a>
                    </div>
                    <p>Если кнопка не работает, скопируйте и вставьте ссылку в браузер:</p>
                    <p style="word-break: break-all; background-color: #f9f9f9; padding: 10px; border-radius: 5px; font-size: 12px;">
                        {reset_url}
                    </p>
                    <p class="warning">⚠️ Ссылка действительна в течение 1 часа.</p>
                    <p>Если вы не запрашивали сброс пароля, просто проигнорируйте это письмо. Ваш пароль останется без изменений.</p>
                    <p>С уважением,<br>Команда «Дневник диабетика»</p>
                </div>
                <div class="footer">
                    <p>© 2026 Дневник диабетика. Все права защищены.</p>
                </div>
            </div>
        </body>
        </html>
        """
        return self.send_email(to_email, "Сброс пароля в Дневнике диабетика", html_content)

    def send_confirm_email(self, to_email: str, confirm_token: str):
        confirm_url = f"{BASE_URL}/confirm-email?token={confirm_token}"
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Подтверждение регистрации</title>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; margin: 0; padding: 20px; background-color: #f4f4f4; }}
                .container {{ max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); overflow: hidden; }}
                .header {{ background-color: #4CAF50; padding: 20px; text-align: center; }}
                .header h1 {{ color: white; margin: 0; font-size: 24px; }}
                .content {{ padding: 30px 20px; }}
                .button {{ display: inline-block; background-color: #4CAF50; color: white; text-decoration: none; padding: 12px 24px; border-radius: 8px; font-weight: bold; margin: 20px 0; }}
                .footer {{ background-color: #f8f9fa; padding: 15px; text-align: center; font-size: 12px; color: #777; border-top: 1px solid #eee; }}
                @media only screen and (max-width: 600px) {{ .content {{ padding: 20px 15px; }} .button {{ display: block; text-align: center; }} }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Добро пожаловать!</h1>
                </div>
                <div class="content">
                    <p>Здравствуйте!</p>
                    <p>Спасибо за регистрацию в приложении <strong>«Дневник диабетика»</strong>.</p>
                    <p>Для завершения регистрации и активации аккаунта, пожалуйста, подтвердите ваш email, нажав на кнопку ниже:</p>
                    <div style="text-align: center;">
                        <a href="{confirm_url}" class="button">Подтвердить email</a>
                    </div>
                    <p>Если кнопка не работает, скопируйте ссылку в браузер:</p>
                    <p style="word-break: break-all; background-color: #f9f9f9; padding: 10px; border-radius: 5px; font-size: 12px;">{confirm_url}</p>
                    <p>Ссылка действительна 24 часа.</p>
                    <p>Если вы не регистрировались, просто проигнорируйте это письмо.</p>
                    <p>С уважением,<br>Команда «Дневник диабетика»</p>
                </div>
                <div class="footer">
                    <p>© 2026 Дневник диабетика. Все права защищены.</p>
                </div>
            </div>
        </body>
        </html>
        """
        return self.send_email(to_email, "Подтверждение регистрации в Дневнике диабетика", html_content)


def create_email_token(email: str, token_type: str = "reset") -> str:
    expire = datetime.utcnow() + timedelta(hours=1 if token_type == "reset" else 24)
    payload = {"sub": email, "type": token_type, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_email_token(token: str, token_type: str = "reset") -> str | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        ttype = payload.get("type")
        if email and ttype == token_type:
            return email
    except JWTError:
        pass
    return None


email_service = EmailService()