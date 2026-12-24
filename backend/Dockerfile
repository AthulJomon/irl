FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml ./
COPY irl_api ./irl_api
RUN pip install --no-cache-dir .

COPY alembic.ini ./
COPY migrations ./migrations
COPY seed ./seed

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn irl_api.main:app --host 0.0.0.0 --port 8000"]
