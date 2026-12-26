# Every part of ROX as one image each: web, gateway, voice, worker, setup and computer. compose.yaml builds and starts them.
FROM node:26-bookworm-slim AS web
RUN npm install -g pnpm@10.11.0
WORKDIR /app
COPY client/package.json client/pnpm-lock.yaml client/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY client ./
ARG NEXT_PUBLIC_GATEWAY_URL=http://localhost:8080
RUN NEXT_TELEMETRY_DISABLED=1 pnpm build
CMD ["pnpm", "start"]

FROM rust:1-bookworm AS gateway-build
WORKDIR /work
COPY server ./
RUN cargo build --release --locked -p gateway

FROM debian:bookworm-slim AS gateway
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates
COPY --from=gateway-build /work/target/release/gateway /usr/local/bin/gateway
CMD ["gateway"]

FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS python
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /app

FROM python AS voice
COPY agent/pyproject.toml agent/uv.lock ./
RUN uv sync --frozen --no-dev
COPY agent ./
COPY --from=livekit/livekit-server:v1.14.1 /livekit-server voice/bin/livekit-server
RUN python -m voice.setup
CMD ["python", "-m", "voice.server"]

FROM python AS worker
COPY infra/workers/pyproject.toml infra/workers/uv.lock ./
RUN uv sync --frozen --no-dev
COPY infra/workers ./
CMD ["python", "worker.py"]

FROM python AS setup
RUN uv pip install --system "psycopg[binary]>=3.2" "python-dotenv>=1.2"
COPY db ./db

FROM python AS computer
RUN uv pip install --system "e2b>=2.0"
COPY infra/computer ./
CMD ["python", "build.py"]
