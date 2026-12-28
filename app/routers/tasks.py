"""Задачи исполнителям по публикациям."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app import auth, background, crud, schemas
from app.database import get_db
from app.models import PublicationStatus, Role, Task, TaskStatus, User

router = APIRouter(tags=["Задачи"])

ASSIGNEE_STEPS = {
    TaskStatus.NEW: {TaskStatus.IN_PROGRESS},
    TaskStatus.IN_PROGRESS: {TaskStatus.REVIEW},
    TaskStatus.REVISION: {TaskStatus.IN_PROGRESS, TaskStatus.REVIEW},
}
EDITOR_STEPS = {TaskStatus.REVIEW: {TaskStatus.DONE, TaskStatus.REVISION}}


@router.post(
    "/publications/{publication_id}/tasks",
    response_model=schemas.TaskOut,
    status_code=status.HTTP_201_CREATED,
    summary="Поставить задачу",
)
def create_task(
    publication_id: int,
    data: schemas.TaskCreate,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(auth.require_role(Role.MODERATOR)),
):
    publication = crud.get_publication(db, publication_id, user)
    if publication.status == PublicationStatus.PUBLISHED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Публикация уже вышла")
    assignee = db.get(User, data.assignee_id)
    if assignee is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Исполнитель не найден")
    task = Task(
        title=data.title,
        brief=data.brief,
        deadline=data.deadline,
        publication=publication,
        assignee=assignee,
    )
    db.add(task)
    db.commit()
    tasks.add_task(background.notify_new_task, assignee.email, task.title)
    return task


@router.get(
    "/publications/{publication_id}/tasks",
    response_model=list[schemas.TaskOut],
    summary="Задачи публикации",
)
def publication_tasks(
    publication_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    crud.get_publication(db, publication_id, user)
    return db.scalars(
        select(Task)
        .where(Task.publication_id == publication_id)
        .options(joinedload(Task.assignee))
        .order_by(Task.id)
    ).all()


@router.get("/tasks/my", response_model=list[schemas.TaskOut], summary="Мои задачи")
def my_tasks(
    db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)
):
    return db.scalars(
        select(Task)
        .where(Task.assignee_id == user.id)
        .options(joinedload(Task.assignee))
        .order_by(Task.id)
    ).all()


@router.patch(
    "/tasks/{task_id}/status",
    response_model=schemas.TaskOut,
    summary="Сменить статус",
)
def change_status(
    task_id: int,
    data: schemas.TaskStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    """Исполнитель: new → in_progress → review. Редактор: review → done/revision."""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Задача не найдена")
    is_assignee = task.assignee_id == user.id
    is_editor = auth.has_role(user, Role.MODERATOR)
    if not is_assignee and not is_editor:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Это чужая задача")
    allowed = set()
    if is_assignee:
        allowed |= ASSIGNEE_STEPS.get(task.status, set())
    if is_editor:
        allowed |= EDITOR_STEPS.get(task.status, set())
    if data.status not in allowed:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Нельзя перевести задачу из {task.status.value} в {data.status.value}",
        )
    task.status = data.status
    db.commit()
    return task
