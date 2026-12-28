"""Публикации контент-плана, рубрики и комментарии."""

from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app import auth, background, crud, schemas
from app.database import get_db
from app.models import (
    Comment,
    Publication,
    PublicationStatus,
    Role,
    Tag,
    Task,
    TaskStatus,
    User,
    utcnow,
)

router = APIRouter(tags=["Публикации"])


@router.get(
    "/publications/",
    response_model=schemas.PublicationPage,
    summary="Список публикаций",
)
def list_publications(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    author_id: int | None = None,
    status: PublicationStatus | None = None,
    tag: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort_by: crud.SortField = "created_at",
    order: crud.SortOrder = "desc",
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    """Гость видит только вышедшие публикации, участник команды и черновики."""
    query = crud.filter_publications(
        crud.visible_publications(user),
        author_id,
        status,
        tag,
        created_from,
        created_to,
    )
    return crud.paginate(db, query, page, size, sort_by, order)


@router.get(
    "/publications/published",
    response_model=schemas.PublicationPage,
    summary="Только вышедшие",
)
def list_published(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return crud.paginate(db, crud.visible_publications(None), page, size)


@router.get(
    "/publications/search",
    response_model=schemas.PublicationPage,
    summary="Поиск",
)
def search(
    q: str = Query(min_length=1),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    """В SQLite ищет по названию, в PostgreSQL ещё и по тексту."""
    query = crud.search_publications(db, crud.visible_publications(user), q)
    return crud.paginate(db, query, page, size)


@router.get(
    "/publications/feed",
    response_model=schemas.PublicationFeed,
    summary="Лента с курсором",
)
def feed(
    cursor: int | None = Query(None, description="next_cursor прошлого ответа"),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    """Быстрее обычных страниц на больших объёмах: база не считает пропуски."""
    query = crud.visible_publications(user)
    if cursor is not None:
        query = query.where(Publication.id < cursor)
    query = crud.with_related(query).order_by(Publication.id.desc())
    items = db.scalars(query.limit(limit + 1)).all()
    has_more = len(items) > limit
    items = items[:limit]
    return {"items": items, "next_cursor": items[-1].id if has_more else None}


@router.get(
    "/publications/{publication_id}",
    response_model=schemas.PublicationOut,
    summary="Одна публикация",
)
def read_publication(
    publication_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    publication = crud.get_publication(db, publication_id, user)
    if publication.status == PublicationStatus.PUBLISHED:
        crud.add_view(db, publication)
    return publication


@router.post(
    "/publications/",
    response_model=schemas.PublicationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать черновик",
)
def create_publication(
    data: schemas.PublicationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    """Автор берётся из токена. Недостающие рубрики создаются сами."""
    return crud.create_publication(db, data, user)


@router.put(
    "/publications/{publication_id}",
    response_model=schemas.PublicationOut,
    summary="Заменить целиком",
)
def replace_publication(
    publication_id: int,
    data: schemas.PublicationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    publication = crud.get_publication(db, publication_id, user)
    return crud.update_publication(db, publication, data.model_dump(), user)


@router.patch(
    "/publications/{publication_id}",
    response_model=schemas.PublicationOut,
    summary="Изменить часть полей",
)
def edit_publication(
    publication_id: int,
    data: schemas.PublicationPartialUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    publication = crud.get_publication(db, publication_id, user)
    changes = data.model_dump(exclude_unset=True)
    return crud.update_publication(db, publication, changes, user)


@router.patch(
    "/publications/{publication_id}/publish",
    response_model=schemas.PublicationOut,
    summary="Опубликовать",
)
def publish(
    publication_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(auth.require_role(Role.MODERATOR)),
):
    """Публикует редактор, когда все задачи по материалу готовы."""
    publication = crud.get_publication(db, publication_id, user)
    if publication.status == PublicationStatus.PUBLISHED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Публикация уже вышла")
    unfinished = db.scalar(
        select(Task.id)
        .where(Task.publication_id == publication.id, Task.status != TaskStatus.DONE)
        .limit(1)
    )
    if unfinished:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Сначала завершите все задачи публикации"
        )
    publication.status = PublicationStatus.PUBLISHED
    publication.published_at = utcnow()
    db.commit()
    return publication


@router.delete(
    "/publications/{publication_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить",
)
def delete_publication(
    publication_id: int,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    """Мягкое удаление: запись скрывается, администратор может её вернуть."""
    publication = crud.get_publication(db, publication_id, user)
    crud.check_can_delete(publication, user)
    publication.is_active = False
    db.commit()
    tasks.add_task(background.log_deletion, user.username, publication_id)


@router.post(
    "/publications/{publication_id}/restore",
    response_model=schemas.PublicationOut,
    summary="Восстановить",
    dependencies=[Depends(auth.require_role(Role.ADMIN))],
)
def restore(publication_id: int, db: Session = Depends(get_db)):
    publication = db.get(Publication, publication_id)
    if publication is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Публикация не найдена")
    publication.is_active = True
    db.commit()
    return publication


# ---------- Рубрики ----------


@router.get("/tags/", response_model=list[schemas.TagOut], summary="Все рубрики")
def list_tags(db: Session = Depends(get_db)):
    return db.scalars(select(Tag).order_by(Tag.name)).all()


@router.get(
    "/publications/{publication_id}/tags",
    response_model=list[schemas.TagOut],
    summary="Рубрики публикации",
)
def publication_tags(
    publication_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    return crud.get_publication(db, publication_id, user).tags


@router.get(
    "/tags/{tag_id}/publications",
    response_model=schemas.PublicationPage,
    summary="Публикации рубрики",
)
def tag_publications(
    tag_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    if db.get(Tag, tag_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рубрика не найдена")
    query = crud.visible_publications(user).where(
        Publication.tags.any(Tag.id == tag_id)
    )
    return crud.paginate(db, query, page, size)


# ---------- Комментарии ----------


@router.post(
    "/publications/{publication_id}/comments",
    response_model=schemas.CommentOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Комментарии"],
    summary="Оставить правку",
)
def add_comment(
    publication_id: int,
    data: schemas.CommentCreate,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    publication = crud.get_publication(db, publication_id, user)
    comment = Comment(text=data.text, publication=publication, author=user)
    db.add(comment)
    db.commit()
    if publication.author_id != user.id:
        tasks.add_task(
            background.notify_comment,
            publication.author.email,
            publication.title,
            user.username,
        )
    return comment


@router.get(
    "/publications/{publication_id}/comments",
    response_model=list[schemas.CommentOut],
    tags=["Комментарии"],
    summary="Правки к публикации",
)
def list_comments(
    publication_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    crud.get_publication(db, publication_id, user)
    return db.scalars(
        select(Comment)
        .where(Comment.publication_id == publication_id)
        .options(joinedload(Comment.author))
        .order_by(Comment.id)
    ).all()
