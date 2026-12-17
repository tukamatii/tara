FROM ghcr.io/astral-sh/uv:0.13.17 AS uv

FROM python:3.14.11-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY manage.py gunicorn.conf.py ./
COPY tara tara
COPY kegs kegs
RUN TARA_SECRET_KEY=collectstatic-only .venv/bin/python manage.py collectstatic --noinput -v0

FROM python:3.14.11-slim-trixie
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin tara \
    && install -d -o tara -g tara -m 750 /data
COPY --from=build /app /app
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TARA_DATA_DIR=/data
WORKDIR /app
USER tara
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3).status != 200)"]
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn tara.wsgi"]
