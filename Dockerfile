FROM python:3.11-slim

WORKDIR /app

# Копируем все Python-файлы проекта
COPY *.py ./

# Открываем порт 80 для health-check
EXPOSE 80

# Headless режим по умолчанию (для CI/Docker без дисплея)
ENV MORE_THAN_CHESS_HEADLESS=1

# Запуск приложения
CMD ["python", "app.py"]