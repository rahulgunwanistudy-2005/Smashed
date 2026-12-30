FROM node:24-slim AS web
WORKDIR /web
RUN npm install -g pnpm@11
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM python:3.11-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /bin/uv
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY smashed/ smashed/
RUN uv sync --frozen --no-dev
COPY --from=web /web/dist web/dist
ENV PORT=8000
EXPOSE 8000
# One process on purpose: a call's worker and its watchers live in memory together.
CMD ["sh", "-c", "exec .venv/bin/uvicorn --factory smashed.app:create_app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'"]
