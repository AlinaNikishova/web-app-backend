"""Запросы к базе и бизнес-правила публикаций."""

from datetime import datetime
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app import config
from app.auth import has_role
from app.models import Publication, PublicationStatus, Role, Tag, User
from app.schemas import PublicationCreate

DRAFT = PublicationStatus.DRAFT
PUBLISHED = PublicationStatus.PUBLISHED

SortField = Literal["created_at", "title"]
SortOrder = Literal["asc", "desc"]


def visible_publications(user: User | None) -> Select:
    """Черновики видит только команда, гостям доступны вышедшие посты."""
    query = select(Publication).where(Publication.is_active)
    if user is None:
        query = query.where(Publication.status == PUBLISHED)
    return query


def with_related(query: Select) -> Select:
    """Загружает автора и рубрики заранее, чтобы не было N+1 запросов."""
    return query.options(joinedload(Publication.author), selectinload(Publication.tags))


def get_publication(db: Session, publication_id: int, user: User | None) -> Publication:
    query = visible_publications(user).where(Publication.id == publication_id)
    publication = db.scalar(with_related(query))
    if publication is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Публикация не найдена")
    return publication


def filter_publications(
    query: Select,
    author_id: int | None = None,
    status_: PublicationStatus | None = None,
    tag: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
) -> Select:
    if author_id is not None:
        query = query.where(Publication.author_id == author_id)
    if status_ is not None:
        query = query.where(Publication.status == status_)
    if tag:
        query = query.where(Publication.tags.any(Tag.name == tag.strip().lower()))
    if created_from is not None:
        query = query.where(Publication.created_at >= created_from)
    if created_to is not None:
        query = query.where(Publication.created_at <= created_to)
    return query


def paginate(
    db: Session,
    query: Select,
    page: int,
    size: int,
    sort_by: SortField = "created_at",
    order: SortOrder = "desc",
) -> dict:
    """Два запроса: один считает записи, второй загружает страницу целиком."""
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    column = getattr(Publication, sort_by)
    directions = (
        (column.asc(), Publication.id.asc())
        if order == "asc"
        else (column.desc(), Publication.id.desc())
    )
    items = (
        db.scalars(
            query.options(joinedload(Publication.author), joinedload(Publication.tags))
            .order_by(*directions)
            .offset((page - 1) * size)
            .limit(size)
        )
        .unique()
        .all()
    )
    pages = (total + size - 1) // size
    return {
        "items": items,
        "total": total,
        "page": page,
        "size": size,
        "pages": pages,
        "next_page": page + 1 if page < pages else None,
        "prev_page": page - 1 if page > 1 else None,
    }


def search_publications(db: Session, query: Select, text: str) -> Select:
    """PostgreSQL ищет с учётом форм слов, SQLite ищет вхождение строки."""
    pattern = text.strip().lower()
    by_title = func.lower(Publication.title).contains(pattern, autoescape=True)
    if db.get_bind().dialect.name != "postgresql":
        return query.where(by_title)
    document = func.to_tsvector(
        "russian", Publication.title + " " + Publication.content
    )
    words = func.websearch_to_tsquery("russian", text)
    return query.where(or_(by_title, document.bool_op("@@")(words)))


def get_or_create_tags(db: Session, names: list[str]) -> list[Tag]:
    if not names:
        return []
    found = {
        tag.name: tag for tag in db.scalars(select(Tag).where(Tag.name.in_(names)))
    }
    for name in names:
        if name not in found:
            found[name] = Tag(name=name)
            db.add(found[name])
    return [found[name] for name in names]


def create_publication(db: Session, data: PublicationCreate, author: User):
    drafts = db.scalar(
        select(func.count())
        .select_from(Publication)
        .where(
            Publication.author_id == author.id,
            Publication.status == DRAFT,
            Publication.is_active,
        )
    )
    if drafts >= config.MAX_DRAFTS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Нельзя держать больше {config.MAX_DRAFTS} черновиков",
        )
    publication = Publication(
        title=data.title,
        content=data.content,
        planned_at=data.planned_at,
        author=author,
        status=DRAFT,
        tags=get_or_create_tags(db, data.tags),
    )
    db.add(publication)
    db.commit()
    return publication


def update_publication(
    db: Session, publication: Publication, changes: dict, user: User
) -> Publication:
    if publication.author_id != user.id and not has_role(user, Role.ADMIN):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Изменять может только автор или администратор"
        )
    if publication.status == PUBLISHED:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Вышедшую публикацию нельзя редактировать"
        )
    if "tags" in changes:
        publication.tags = get_or_create_tags(db, changes.pop("tags"))
    for name, value in changes.items():
        setattr(publication, name, value)
    db.commit()
    return publication


def check_can_delete(publication: Publication, user: User) -> None:
    if has_role(user, Role.MODERATOR):
        return
    if publication.author_id != user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Чужую публикацию удаляет только редактор"
        )
    if publication.status == PUBLISHED:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Вышедшую публикацию удаляет только редактор"
        )


def add_view(db: Session, publication: Publication) -> None:
    """Прибавляем прямо в базе, чтобы одновременные просмотры не терялись."""
    db.execute(
        update(Publication)
        .where(Publication.id == publication.id)
        .values(views=Publication.views + 1, updated_at=Publication.updated_at)
    )
    db.commit()
