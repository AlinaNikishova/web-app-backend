"""Точка входа приложения POSTER."""

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import background, config
from app.routers import basic, publications, reports, tasks, users

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger("poster")


async def clean_reports_daily():
    while True:
        try:
            removed = await asyncio.to_thread(background.clean_old_reports)
            logger.info("Очистка отчётов: удалено %s", removed)
        except OSError:
            logger.exception("Не удалось очистить старые отчёты")
        await asyncio.sleep(24 * 60 * 60)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cleaner = asyncio.create_task(clean_reports_daily())
    yield
    cleaner.cancel()


app = FastAPI(
    title=config.APP_NAME,
    version="1.0.0",
    description=(
        "Контент-план, задачи и правки медиаотдела IT-сообщества.\n\n"
        "Чтобы проверить закрытые методы: зарегистрируйтесь через "
        "**POST /users/**, нажмите **Authorize** и введите логин и пароль.\n\n"
        "Роли: `user` исполнитель, `moderator` SMM-редактор, "
        "`admin` руководитель медиаотдела."
    ),
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    logger.info(
        "%s %s -> %s, %.0f мс",
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started) * 1000,
    )
    return response


# Последний добавленный слой оказывается внешним и первым получает запрос,
# поэтому CORS добавляем после остальных middleware.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials="*" not in config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

for module in (basic, users, publications, tasks, reports):
    app.include_router(module.router)
