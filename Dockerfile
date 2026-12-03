FROM node:22-slim AS web
WORKDIR /web/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/frontend/dist /app/frontend/dist
RUN DEBUG=True DATABASE_URL=sqlite:///:memory: python manage.py collectstatic --noinput \
    && useradd --create-home app && chown -R app /app
USER app
# Run `python manage.py migrate` and `ingest_knowledge` once per release, not on every start.
CMD gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --threads 8 --timeout 120
