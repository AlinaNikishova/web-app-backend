"""Отчёты по публикациям, которые создаются в фоне."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app import auth, background, crud, schemas
from app.database import get_db
from app.models import Role, User

router = APIRouter(tags=["Отчёты"])


def find_report(task_id: str, user: User = Depends(auth.get_current_user)) -> dict:
    report = background.reports.get(task_id)
    if report is None or (
        report["user_id"] != user.id and not auth.has_role(user, Role.ADMIN)
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Отчёт не найден")
    return report


@router.post(
    "/publications/{publication_id}/report",
    response_model=schemas.ReportStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Запустить отчёт",
)
def create_report(
    publication_id: int,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    """Отвечает сразу, а файл создаётся в фоне."""
    publication = crud.get_publication(db, publication_id, user)
    if publication.author_id != user.id and not auth.has_role(user, Role.MODERATOR):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Отчёт доступен автору и редакторам"
        )
    task_id = background.start_report(publication, user.id)
    tasks.add_task(background.generate_report, task_id, publication.id)
    return {"task_id": task_id, "status": "pending"}


@router.get(
    "/report/{task_id}/status",
    response_model=schemas.ReportStatus,
    summary="Статус отчёта",
)
def report_status(task_id: str, report: dict = Depends(find_report)):
    ready = report["status"] == "done"
    return {
        "task_id": task_id,
        "status": report["status"],
        "download_url": f"/report/{task_id}/download" if ready else None,
    }


@router.get("/report/{task_id}/download", summary="Скачать отчёт")
def download_report(task_id: str, report: dict = Depends(find_report)):
    if report["status"] != "done" or not report["path"].exists():
        raise HTTPException(status.HTTP_409_CONFLICT, "Отчёт ещё не готов")
    return FileResponse(
        report["path"], media_type="text/plain", filename=f"report_{task_id}.txt"
    )
