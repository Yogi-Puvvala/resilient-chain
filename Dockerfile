FROM node:24-bookworm-slim AS ui
WORKDIR /build
RUN npm install --global pnpm@11.25.0
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm run build

FROM python:3.14-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8000
WORKDIR /srv/backend
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY backend/app ./app
COPY fixtures/scenarios.json /srv/fixtures/scenarios.json
COPY --from=ui /build/dist /srv/frontend/dist
ENV HOME=/data
RUN mkdir -p /data && chown 10001:10001 /data
USER 10001:10001
RUN python -m app.preflight
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/api/v1/health',timeout=3).close()"
CMD ["python","-m","app.serve"]
