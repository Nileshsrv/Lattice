# syntax=docker/dockerfile:1
# Lattice: one image = built SPA + FastAPI API + compute worker + Chromium (PDF).

# ---- 1. Frontend build ------------------------------------------------------
FROM node:20-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Runtime -------------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    LATTICE_ENV=production \
    LATTICE_DATA_DIR=/data
WORKDIR /app

COPY server/requirements.txt server/requirements.txt
RUN pip install -r server/requirements.txt \
 && python -m playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

COPY server/ server/
COPY sample_data/ sample_data/
COPY --from=web /web/dist frontend/dist

RUN useradd --system --uid 10001 --home /app lattice \
 && mkdir -p /data && chown -R lattice:lattice /data
USER lattice
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"

# One worker by design: the presence hub and run orchestrator are in-process.
# Proxy headers are trusted because only the reverse proxy can reach this port.
CMD ["uvicorn", "lattice.app:app", "--app-dir", "server", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
