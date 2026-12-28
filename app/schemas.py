"""Pydantic-схемы запросов и ответов."""

import re
from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.config import FORBIDDEN_WORDS
from app.models import PublicationStatus, Role, TaskStatus


class ORMModel(BaseModel):
    """В Pydantic 2 from_attributes заменяет прежний orm_mode."""

    model_config = ConfigDict(from_attributes=True)


# ---------- Проверки полей ----------


def check_title(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Название не может быть пустым")
    words = set(re.findall(r"\w+", value.lower()))
    if words.intersection(FORBIDDEN_WORDS):
        raise ValueError("Название содержит запрещённое слово")
    return value


def clean_tags(value: list[str]) -> list[str]:
    """Убирает пробелы, решётку и повторы, приводит к нижнему регистру."""
    names = [name.strip().lstrip("#").lower() for name in value]
    if any(not name or len(name) > 50 for name in names):
        raise ValueError("Рубрика должна содержать от 1 до 50 символов")
    return list(dict.fromkeys(names))


Title = Annotated[str, Field(max_length=255), AfterValidator(check_title)]
TagNames = Annotated[list[str], Field(max_length=10), AfterValidator(clean_tags)]


# ---------- Пользователи и вход ----------


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8)
    password_confirm: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "username": "designer",
                "email": "designer@example.com",
                "password": "Poster!2026",
                "password_confirm": "Poster!2026",
            }
        }
    )

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Пароль слишком длинный: bcrypt учитывает 72 байта")
        if not re.search(r"\d", value):
            raise ValueError("Добавьте в пароль цифру")
        if not any(char.isupper() for char in value):
            raise ValueError("Добавьте в пароль заглавную букву")
        if not re.search(r"[^\w\s]", value):
            raise ValueError("Добавьте в пароль спецсимвол")
        return value

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.password_confirm:
            raise ValueError("Пароли не совпадают")
        return self


class UserShort(ORMModel):
    """Автор внутри публикации: без почты."""

    id: int
    username: str


class UserOut(UserShort):
    email: EmailStr
    role: Role
    created_at: datetime


class RoleUpdate(BaseModel):
    role: Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPair(Token):
    refresh_token: str


class RefreshRequest(BaseModel):
    refresh_token: str


# ---------- Рубрики ----------


class TagOut(ORMModel):
    id: int
    name: str


# ---------- Публикации ----------


class PublicationCreate(BaseModel):
    title: Title
    content: str = Field(min_length=1)
    planned_at: datetime | None = None
    tags: TagNames = []

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "Анонс интенсива по Python",
                "content": "Встречаемся в субботу в 12:00.",
                "planned_at": "2027-02-01T12:00:00+07:00",
                "tags": ["анонс", "python"],
            }
        }
    )


class PublicationUpdate(BaseModel):
    """PUT: нужно передать все поля."""

    title: Title
    content: str = Field(min_length=1)
    planned_at: datetime | None
    tags: TagNames


class PublicationPartialUpdate(BaseModel):
    """PATCH: передаются только изменяемые поля."""

    title: Title | None = None
    content: str | None = Field(default=None, min_length=1)
    planned_at: datetime | None = None
    tags: TagNames | None = None

    @model_validator(mode="after")
    def no_nulls(self):
        for name in ("title", "content", "tags"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"Поле {name} нельзя сделать пустым")
        return self


class PublicationOut(ORMModel):
    id: int
    title: str
    content: str
    planned_at: datetime | None
    status: PublicationStatus
    published_at: datetime | None
    views: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    author: UserShort
    tags: list[TagOut] = []


class PublicationPage(BaseModel):
    items: list[PublicationOut]
    total: int
    page: int
    size: int
    pages: int
    next_page: int | None
    prev_page: int | None


class PublicationFeed(BaseModel):
    items: list[PublicationOut]
    next_cursor: int | None


# ---------- Задачи и комментарии ----------


class TaskCreate(BaseModel):
    title: Title
    brief: str = Field(min_length=1, description="Техническое задание")
    deadline: datetime | None = None
    assignee_id: int


class TaskStatusUpdate(BaseModel):
    status: TaskStatus


class TaskOut(ORMModel):
    id: int
    title: str
    brief: str
    deadline: datetime | None
    status: TaskStatus
    publication_id: int
    assignee: UserShort
    created_at: datetime


class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class CommentOut(ORMModel):
    id: int
    text: str
    author: UserShort
    created_at: datetime


# ---------- Отчёты и статистика ----------


class ReportStarted(BaseModel):
    task_id: str
    status: str


class ReportStatus(ReportStarted):
    download_url: str | None = None


class Stats(BaseModel):
    users: int
    publications: int
    drafts: int
    published: int
    tasks: int
    comments: int
    views: int
