FROM python:3.12-slim-bookworm AS dependencies
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src:/app PATH=/app/.venv/bin:$PATH
COPY pyproject.toml uv.lock .python-version ./
# Workers start after every crash. Bytecode in the image keeps that start short.
RUN pip install --no-cache-dir uv==0.14.0 && uv sync --frozen --no-dev --no-install-project --no-python-downloads --compile-bytecode

FROM dependencies AS backend
COPY src ./src
COPY services ./services
COPY db ./db
RUN python -m compileall -q src services
USER 10001:10001
CMD ["uvicorn","crashsafe.api:create_api","--factory","--host","0.0.0.0","--no-access-log","--port","8000"]

FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web .
RUN npm run build

FROM nginx:1.30-alpine AS web
COPY infra/nginx.conf /etc/nginx/nginx.conf
COPY --from=frontend /web/dist /usr/share/nginx/html
USER nginx
ENTRYPOINT ["nginx","-g","daemon off;"]

FROM postgres:18-bookworm AS evaluation
COPY --from=dependencies /usr/local/ /usr/local/
COPY --from=backend /app /app
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src:/app PATH=/app/.venv/bin:/usr/lib/postgresql/18/bin:$PATH
COPY eval/*.py ./eval/
RUN mkdir -p /results && chown postgres:postgres /results
USER postgres
ENTRYPOINT ["python","-m","eval.matrix"]
CMD ["--profile","smoke","--output","/results/smoke"]
