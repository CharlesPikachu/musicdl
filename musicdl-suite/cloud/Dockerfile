FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    MUSICDL_WORK_DIR=/data/musicdl \
    MUSICDL_CACHE_DIR=/data/.cache

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

VOLUME ["/data/musicdl"]
EXPOSE 8765

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
