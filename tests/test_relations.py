import pytest


def test_user_publications(client, author, stranger, make_post):
    post = make_post(author)
    make_post(stranger)
    url = f"/users/{post['author']['id']}/publications"
    data = client.get(url, headers=author).json()
    assert [item["id"] for item in data["items"]] == [post["id"]]
    assert client.get(url).json()["total"] == 0
    assert client.get("/users/999/publications").status_code == 404


def test_tags_are_shared(client, author, make_post):
    first = make_post(author, tags=["анонс"])
    second = make_post(author, tags=["анонс", "python"])
    assert len(client.get("/tags/").json()) == 2
    tag_id = first["tags"][0]["id"]
    data = client.get(f"/tags/{tag_id}/publications", headers=author).json()
    assert {item["id"] for item in data["items"]} == {first["id"], second["id"]}
    tags = client.get(f"/publications/{second['id']}/tags", headers=author).json()
    assert [tag["name"] for tag in tags] == ["python", "анонс"]
    assert client.get("/tags/999/publications").status_code == 404


def test_comments(client, author, stranger, make_post):
    url = f"/publications/{make_post(author)['id']}/comments"
    assert client.post(url, json={"text": "Правка"}).status_code == 401
    response = client.post(url, json={"text": "Правка"}, headers=stranger)
    assert response.status_code == 201
    comments = client.get(url, headers=author).json()
    assert comments[0]["author"]["username"] == "stranger"
    assert client.post(url, json={"text": ""}, headers=author).status_code == 422


@pytest.fixture
def task(client, author, stranger, editor, make_post):
    """Задача исполнителю stranger по публикации author."""
    post = make_post(author)
    user_id = client.get("/users/me", headers=stranger).json()["id"]
    body = {"title": "Обложка", "brief": "1080×1080", "assignee_id": user_id}
    url = f"/publications/{post['id']}/tasks"
    response = client.post(url, json=body, headers=editor)
    assert response.status_code == 201
    return response.json()


def test_task_workflow_blocks_publishing(client, author, stranger, editor, task):
    url = f"/tasks/{task['id']}/status"
    publish = f"/publications/{task['publication_id']}/publish"

    def move(status, headers):
        return client.patch(url, json={"status": status}, headers=headers).status_code

    assert client.patch(publish, headers=editor).status_code == 409
    assert move("in_progress", author) == 403
    assert move("done", stranger) == 400
    assert move("in_progress", stranger) == 200
    assert move("review", stranger) == 200
    assert move("done", stranger) == 400
    assert move("revision", editor) == 200
    assert move("review", stranger) == 200
    assert move("done", editor) == 200
    assert client.patch(publish, headers=editor).status_code == 200


def test_task_lists_and_errors(client, author, stranger, editor, task):
    mine = client.get("/tasks/my", headers=stranger).json()
    assert [item["id"] for item in mine] == [task["id"]]
    url = f"/publications/{task['publication_id']}/tasks"
    assert len(client.get(url, headers=author).json()) == 1
    body = {"title": "Фото", "brief": "Репортаж", "assignee_id": 999}
    assert client.post(url, json=body, headers=author).status_code == 403
    assert client.post(url, json=body, headers=editor).status_code == 404
    response = client.patch(
        "/tasks/999/status", json={"status": "done"}, headers=editor
    )
    assert response.status_code == 404


def test_no_tasks_for_published(client, author, editor, make_post):
    url = f"/publications/{make_post(author)['id']}"
    client.patch(f"{url}/publish", headers=editor)
    body = {"title": "Фото", "brief": "Репортаж", "assignee_id": 1}
    assert client.post(f"{url}/tasks", json=body, headers=editor).status_code == 400
