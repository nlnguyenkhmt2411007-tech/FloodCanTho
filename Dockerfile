FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --include=dev
COPY frontend/ ./
ARG VITE_GOOGLE_CLIENT_ID
ENV VITE_GOOGLE_CLIENT_ID=${VITE_GOOGLE_CLIENT_ID}
RUN npm run lint && npm run build

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.production.txt /app/requirements.production.txt
RUN python -m pip install --no-cache-dir -r /app/requirements.production.txt && python -m pip check
COPY backend/ ./backend/
COPY config/ ./config/
COPY models/ ./models/
COPY data/ ./data/
COPY tools/ ./tools/
COPY DATA_SOURCE.md ./DATA_SOURCE.md
COPY --from=frontend-build /build/dist ./frontend/dist/
RUN mkdir -p /app/data/community
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn backend.production:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
