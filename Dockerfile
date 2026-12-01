FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY main.py ./
COPY migrator ./migrator

# Bot memakai long-polling (tidak butuh port/HTTP). Jalankan sebagai worker.
CMD ["python", "main.py"]
