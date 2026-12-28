"""Общие фикстуры: у каждого теста своя чистая база в памяти."""

import os

# Настройки читаются при импорте приложения, поэтому задаём их заранее
os.environ["SECRET_KEY"] = "test-secret"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"
os.environ["FORBIDDEN_WORDS"] = "дурак"
os.environ["MAX_DRAFTS"] = "10"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import background, config, database  # noqa: E402
from app.auth import create_access_token, get_password_hash  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402

PASSWORD = "Poster!2026"


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    database.Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False)


@pytest.fixture
def client(session_factory, monkeypatch, tmp_path):
    def override_get_db():
        with session_factory() as db:
            yield db

    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path / "reports")
    background.reports.clear()
    app.dependency_overrides[database.get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(client, session_factory):
    """Создаёт пользователя и возвращает заголовок с его токеном."""

    def make(username: str, role: Role = Role.USER) -> dict:
        with session_factory() as db:
            db.add(
                User(
                    username=username,
                    email=f"{username}@example.com",
                    hashed_password=get_password_hash(PASSWORD),
                    role=role,
                )
            )
            db.commit()
            user = db.query(User).filter_by(username=username).one()
            return {"Authorization": f"Bearer {create_access_token(user)}"}

    return make


@pytest.fixture
def author(make_user):
    return make_user("author")


@pytest.fixture
def stranger(make_user):
    return make_user("stranger")


@pytest.fixture
def editor(make_user):
    return make_user("editor", Role.MODERATOR)


@pytest.fixture
def admin(make_user):
    return make_user("admin", Role.ADMIN)


@pytest.fixture
def make_post(client):
    def make(headers: dict, **fields) -> dict:
        body = {"title": "Анонс", "content": "Текст", **fields}
        response = client.post("/publications/", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    return make
