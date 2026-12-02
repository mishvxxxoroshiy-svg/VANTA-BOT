FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system vanta && useradd --system --gid vanta --home-dir /app vanta \
    && mkdir -p /app/data \
    && chown -R vanta:vanta /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m pip install --upgrade pip \
    && python -m pip install .

USER vanta

CMD ["python", "-m", "vanta.main"]
