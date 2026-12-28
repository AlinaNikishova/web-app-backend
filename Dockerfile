# Этап 1: собираем зависимости
FROM python:3.14-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /venv && /venv/bin/pip install --no-cache-dir -r requirements.txt

# Этап 2: в готовый образ попадают только зависимости и код
FROM python:3.14-slim
ENV PATH="/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /code
RUN useradd --create-home poster && mkdir reports && chown poster reports
COPY --from=builder /venv /venv
COPY alembic.ini entrypoint.sh seed.py ./
COPY migrations ./migrations
COPY app ./app
USER poster
EXPOSE 8000
CMD ["sh", "entrypoint.sh"]
