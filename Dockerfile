FROM node:22-bookworm-slim AS frontend
WORKDIR /frontend
COPY fzfr/package.json fzfr/package-lock.json ./
RUN npm ci
COPY fzfr ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY --from=frontend /frontend/dist ./src/fitwhiz/frontend
COPY tools ./tools
COPY dataset ./dataset
RUN uv sync --frozen --no-dev

ENV PYTHONUNBUFFERED=1
CMD ["sh", "-c", "uv run uvicorn fitwhiz.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
