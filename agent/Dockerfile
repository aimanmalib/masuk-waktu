# The agent service: FastAPI + Pydantic AI, one uvicorn worker. Reached only by the web container, on the project network.
#   docker build -t <id>-agent:<tag> agent/
# Keys arrive at run time through env_file (compose); nothing secret is baked in. No GPU libraries: the models run on Workers AI.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY masuk_waktu ./masuk_waktu
COPY config ./config
COPY data ./data
COPY prompts ./prompts
RUN uv sync --locked --no-dev

FROM python:3.12-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --create-home agent
WORKDIR /app
COPY --from=build --chown=agent:agent /app /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYDANTIC_AI_NO_BANNER=1 \
    MASUK_WAKTU_ENV=demo MASUK_WAKTU_CACHE=/data/cache.sqlite MASUK_WAKTU_LEDGER=/data/neurons.sqlite
USER agent
EXPOSE 8000
# Same probe rhythm as the web image: every 2 s while starting, then every 2 min.
HEALTHCHECK --interval=120s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=4)" || exit 1
CMD ["uvicorn", "--factory", "masuk_waktu.api:create_app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-server-header"]
