FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDIO_HTTPS=true \
    PORT=8080

WORKDIR /srv/storycraft

# Install minimal runtime deps for Pillow & PyAV video/audio encoding
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY skills ./skills
COPY examples/scripts/season1 ./examples/scripts/season1

# Create non-root runtime user and private working data directory
RUN useradd --create-home --shell /usr/sbin/nologin storycraft \
    && mkdir -p /srv/storycraft/data/media /srv/storycraft/data/backups \
    && chown -R storycraft:storycraft /srv/storycraft \
    && chmod 700 /srv/storycraft/data /srv/storycraft/data/media /srv/storycraft/data/backups

USER storycraft

EXPOSE 8080

# Cloud Run injects $PORT and terminates TLS ahead of the container (STUDIO_HTTPS=true enforces __Host- Secure cookies)
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
