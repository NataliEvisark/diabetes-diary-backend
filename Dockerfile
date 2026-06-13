# Используем официальный образ Python с поддержкой PostgreSQL
FROM python:3.12-slim

# Создаем рабочую директорию внутри контейнера
WORKDIR /app

# Устанавливаем системные зависимости, необходимые для PostgreSQL (psycopg2)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Копируем файл с зависимостями в контейнер и устанавливаем их
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь код нашего приложения в контейнер
COPY . .

# Открываем порт, на котором работает приложение (используется в docker-compose)
EXPOSE 8000

# Команда для запуска приложения через uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]