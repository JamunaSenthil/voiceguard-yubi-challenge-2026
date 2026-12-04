
# Stage 1: Build React frontend
FROM node:22.14.0 AS frontend-builder

WORKDIR /app/src/frontend

ARG VITE_LOCAL_DEMO_MODE=false
ENV VITE_LOCAL_DEMO_MODE=${VITE_LOCAL_DEMO_MODE}

COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci

COPY src/frontend/ ./
RUN npm run build


# Stage 2: Python backend
FROM python:3.14.2-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV ENABLE_GOOGLE_STT=true

WORKDIR /app

# Install PocketSphinx build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    cmake \
    build-essential \
    swig \
    && rm -rf /var/lib/apt/lists/*

COPY src/backend/runtime-requirements.txt /tmp/requirements.txt
COPY src/backend/model-requirements.txt /tmp/model-requirements.txt

RUN python -m pip install --upgrade pip==26.3 \
    && python -m pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt \
    && python -m pip install --no-cache-dir --require-hashes -r /tmp/model-requirements.txt \
    && python -m pip install --no-cache-dir pocketsphinx==5.1.1

# Copy backend
COPY src/backend/ ./src/backend/

# Copy built React frontend
COPY --from=frontend-builder /app/src/frontend/dist ./src/frontend/dist

WORKDIR /app/src/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
