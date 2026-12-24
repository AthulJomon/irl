# Pipeline worker image. Build from the repository root:
#   docker build -f pipeline/Dockerfile -t irl-pipeline .
FROM python:3.12-slim
WORKDIR /app
COPY backend/ backend/
COPY pipeline/ pipeline/
RUN pip install --no-cache-dir -e backend -e "pipeline[ocr]"
WORKDIR /app/backend
CMD ["celery", "-A", "irl_pipeline.worker", "worker", "--beat", "--loglevel=info"]
