FROM python:3.11-slim
WORKDIR /app
COPY app.py .
COPY test_unit.py .
EXPOSE 80
CMD ["python", "app.py"]