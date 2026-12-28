"""Фоновые задачи: письма, журнал удалений, отчёты."""

import logging
import time
import uuid

from sqlalchemy import func, select

from app import config, database
from app.models import Comment, Publication, Task, TaskStatus, utcnow

logger = logging.getLogger("poster")

# Статусы отчётов в памяти: после перезапуска сервера они теряются.
# Для нескольких процессов нужен Redis.
reports: dict[str, dict] = {}


def send_email(email: str, subject: str, text: str) -> None:
    """Имитация отправки: письмо записывается в лог."""
    logger.info("Письмо для %s | %s | %s", email, subject, text)


def send_welcome_email(email: str) -> None:
    send_email(email, "Добро пожаловать в POSTER", "Ваш аккаунт создан")


def notify_new_task(email: str, title: str) -> None:
    send_email(email, "Новая задача", title)


def notify_comment(email: str, title: str, author: str) -> None:
    send_email(email, f"Комментарий к «{title}»", f"Написал(а) {author}")


def log_deletion(username: str, publication_id: int) -> None:
    logger.info(
        "Пользователь %s удалил публикацию %s, время %s",
        username,
        publication_id,
        utcnow().isoformat(timespec="seconds"),
    )


def start_report(publication: Publication, user_id: int) -> str:
    task_id = uuid.uuid4().hex
    reports[task_id] = {"status": "pending", "user_id": user_id, "path": None}
    return task_id


def generate_report(task_id: str, publication_id: int) -> None:
    """Считает показатели публикации и сохраняет их в текстовый файл."""
    reports[task_id]["status"] = "running"
    try:
        # Сессия запроса к этому моменту закрыта, поэтому открываем свою
        with database.SessionLocal() as db:
            publication = db.get(Publication, publication_id)
            comments = db.scalar(
                select(func.count()).where(Comment.publication_id == publication_id)
            )
            tasks = db.scalar(
                select(func.count()).where(Task.publication_id == publication_id)
            )
            done = db.scalar(
                select(func.count()).where(
                    Task.publication_id == publication_id,
                    Task.status == TaskStatus.DONE,
                )
            )
            text = (
                f"Отчёт по публикации №{publication.id}\n"
                f"Название: {publication.title}\n"
                f"Автор: {publication.author.username}\n"
                f"Статус: {publication.status.value}\n"
                f"Просмотры: {publication.views}\n"
                f"Комментарии: {comments}\n"
                f"Задачи: {done} из {tasks} готовы\n"
                f"Сформирован: {utcnow():%d.%m.%Y %H:%M} UTC\n"
            )
        config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        path = config.REPORTS_DIR / f"report_{task_id}.txt"
        path.write_text(text, encoding="utf-8")
        reports[task_id].update(status="done", path=path)
    except Exception:
        logger.exception("Не удалось создать отчёт %s", task_id)
        reports[task_id]["status"] = "failed"


def clean_old_reports() -> int:
    """Удаляет отчёты старше REPORT_TTL_DAYS дней."""
    border = time.time() - config.REPORT_TTL_DAYS * 86400
    removed = 0
    for path in config.REPORTS_DIR.glob("report_*.txt"):
        if path.stat().st_mtime < border:
            path.unlink(missing_ok=True)
            reports.pop(path.stem.removeprefix("report_"), None)
            removed += 1
    return removed
