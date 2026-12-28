"""Демо-данные: python seed.py

Пароль всех демо-пользователей берётся из SEED_PASSWORD, а если переменная
не задана, создаётся случайный и выводится на экран.
"""

import os
import secrets

from sqlalchemy import select

from app.auth import get_password_hash
from app.crud import get_or_create_tags
from app.database import SessionLocal
from app.models import (
    Comment,
    Publication,
    PublicationStatus,
    Role,
    Task,
    TaskStatus,
    User,
    utcnow,
)

USERS = [("admin", Role.ADMIN), ("editor", Role.MODERATOR), ("designer", Role.USER)]
POSTS = [
    ("Анонс интенсива по Python", ["анонс", "python"], True),
    ("Итоги осеннего хакатона", ["итоги", "хакатон"], True),
    ("Пять полезных плагинов для Figma", ["полезное", "дизайн"], False),
    ("Набор в медиаотдел", ["анонс", "команда"], False),
]


def main() -> None:
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == "admin")):
            print("Демо-данные уже добавлены")
            return
        password = os.getenv("SEED_PASSWORD") or f"Aa1!{secrets.token_urlsafe(9)}"
        hashed = get_password_hash(password)
        users = {
            name: User(
                username=name,
                email=f"{name}@example.com",
                hashed_password=hashed,
                role=role,
            )
            for name, role in USERS
        }
        db.add_all(users.values())
        posts = []
        for title, tags, published in POSTS:
            post = Publication(
                title=title,
                content=f"Текст публикации «{title}».",
                author=users["editor"],
                tags=get_or_create_tags(db, tags),
            )
            if published:
                post.status = PublicationStatus.PUBLISHED
                post.published_at = utcnow()
            db.add(post)
            db.flush()
            posts.append(post)
        db.add(
            Task(
                title="Обложка для поста",
                brief="Картинка 1080×1080 в фирменных цветах",
                publication=posts[2],
                assignee=users["designer"],
                status=TaskStatus.IN_PROGRESS,
            )
        )
        db.add(
            Comment(
                text="Сделайте заголовок крупнее",
                publication=posts[2],
                author=users["admin"],
            )
        )
        db.commit()
        print("Готово. Логины: " + ", ".join(users))
        if not os.getenv("SEED_PASSWORD"):
            print(f"Пароль для всех: {password}")


if __name__ == "__main__":
    main()
