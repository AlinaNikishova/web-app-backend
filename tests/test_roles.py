import pytest


@pytest.mark.parametrize("path", ["/users/", "/admin/stats"])
def test_admin_pages(client, author, editor, admin, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers=author).status_code == 403
    assert client.get(path, headers=editor).status_code == 403
    assert client.get(path, headers=admin).status_code == 200


def test_user_list_filter(client, author, admin):
    users = client.get("/users/?name=AUTH", headers=admin).json()
    assert [user["username"] for user in users] == ["author"]


def test_change_role_works_with_old_token(client, author, admin):
    user_id = client.get("/users/me", headers=author).json()["id"]
    url = f"/users/{user_id}/role"
    assert client.patch(url, json={"role": "admin"}, headers=author).status_code == 403
    assert client.patch(url, json={"role": "boss"}, headers=admin).status_code == 422
    response = client.patch(url, json={"role": "admin"}, headers=admin)
    assert response.json()["role"] == "admin"
    assert client.get("/admin/stats", headers=author).status_code == 200
    client.patch(url, json={"role": "user"}, headers=admin)
    assert client.get("/admin/stats", headers=author).status_code == 403


def test_admin_cannot_demote_self_or_missing_user(client, admin):
    admin_id = client.get("/users/me", headers=admin).json()["id"]
    body = {"role": "user"}
    own = client.patch(f"/users/{admin_id}/role", json=body, headers=admin)
    assert own.status_code == 400
    missing = client.patch("/users/999/role", json=body, headers=admin)
    assert missing.status_code == 404


def test_stats_numbers(client, author, editor, admin, make_post):
    post = make_post(author)
    make_post(author)
    client.patch(f"/publications/{post['id']}/publish", headers=editor)
    stats = client.get("/admin/stats", headers=admin).json()
    assert (stats["users"], stats["drafts"], stats["published"]) == (3, 1, 1)
