FROM node:20-bookworm-slim AS frontend-builder

WORKDIR /src/apps/frontend-shell

COPY apps/frontend-shell/package*.json ./
RUN npm ci

COPY apps/frontend-shell/ ./
RUN npm run build


FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=10000

RUN useradd --create-home --uid 10001 atlas

WORKDIR /opt/render/project/src/apps/market-api

COPY apps/market-api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=atlas:atlas apps/market-api/ /opt/render/project/src/apps/market-api/
COPY --chown=atlas:atlas --from=frontend-builder /src/apps/frontend-shell/dist /opt/render/project/src/apps/frontend-shell/dist

RUN mkdir -p /opt/render/project/src/.cache /opt/render/project/src/apps/market-api/.cache && \
    chown -R atlas:atlas /opt/render/project/src

USER atlas

EXPOSE 10000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
