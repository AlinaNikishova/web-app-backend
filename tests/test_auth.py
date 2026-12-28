from datetime import timedelta

import pytest

from app.auth import create_access_token, verify_password
from app.models import User
from tests.conftest import PASSWORD


def form(**changes):
    return {
        "username": "alina",
        "email": "alina@example.com",
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        **changes,
    }


def test_register_hides_password_and_stores_hash(client, session_factory):
    response = client.post("/users/", json=form())
    assert response.status_code == 201
    assert response.json()["role"] == "user"
    assert "password" not in response.text
    with session_factory() as db:
        user = db.query(User).one()
        assert user.hashed_password != PASSWORD
        assert verify_password(PASSWORD, user.hashed_password)


def test_cannot_choose_role_at_registration(client):
    assert client.post("/users/", json=form(role="admin")).json()["role"] == "user"


@pytest.mark.parametrize(
    "changes", [{"email": "other@example.com"}, {"username": "other"}]
)
def test_register_duplicate(client, changes):
    client.post("/users/", json=form())
    assert client.post("/users/", json=form(**changes)).status_code == 400


@pytest.mark.parametrize(
    "password", ["Aa1!", "password!1", "Password!", "Password1", "Aa1!" + "я" * 40]
)
def test_register_weak_password(client, password):
    body = form(password=password, password_confirm=password)
    assert client.post("/users/", json=body).status_code == 422


def test_register_passwords_differ(client):
    body = form(password_confirm="Another!2026")
    assert client.post("/users/", json=body).status_code == 422


def test_login_and_me(client):
    client.post("/users/", json=form())
    response = client.post("/login", data={"username": "alina", "password": PASSWORD})
    assert response.status_code == 200
    tokens = response.json()
    assert tokens["token_type"] == "bearer"
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get("/users/me", headers=headers).json()["username"] == "alina"


@pytest.mark.parametrize(
    "username, password",
    [("author", "Wrong!2026"), ("nobody", PASSWORD), ("author", "я" * 50)],
)
def test_login_errors(client, author, username, password):
    data = {"username": username, "password": password}
    assert client.post("/login", data=data).status_code == 401


def test_refresh(client, author):
    tokens = client.post(
        "/login", data={"username": "author", "password": PASSWORD}
    ).json()
    fresh = client.post("/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert fresh.status_code == 200
    headers = {"Authorization": f"Bearer {fresh.json()['access_token']}"}
    assert client.get("/users/me", headers=headers).status_code == 200


def test_token_kinds_are_not_interchangeable(client, author):
    tokens = client.post(
        "/login", data={"username": "author", "password": PASSWORD}
    ).json()
    headers = {"Authorization": f"Bearer {tokens['refresh_token']}"}
    assert client.get("/users/me", headers=headers).status_code == 401
    body = {"refresh_token": tokens["access_token"]}
    assert client.post("/refresh", json=body).status_code == 401


def test_missing_broken_and_expired_token(client, author, session_factory):
    assert client.get("/users/me").status_code == 401
    broken = {"Authorization": "Bearer abc"}
    assert client.get("/users/me", headers=broken).status_code == 401
    with session_factory() as db:
        token = create_access_token(db.query(User).one(), timedelta(seconds=-1))
    expired = {"Authorization": f"Bearer {token}"}
    assert client.get("/users/me", headers=expired).status_code == 401


def test_token_of_deleted_user(client, author, session_factory):
    with session_factory() as db:
        db.query(User).delete()
        db.commit()
    assert client.get("/users/me", headers=author).status_code == 401
