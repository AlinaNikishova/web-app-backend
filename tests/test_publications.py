import pytest
from sqlalchemy import event

FULL = {"title": "Новое", "content": "Другой текст", "planned_at": None, "tags": []}


def test_create_sets_author_and_draft(client, author):
    body = {"title": "Анонс", "content": "Текст", "tags": ["#Python", "python", "IT"]}
    response = client.post("/publications/", json=body, headers=author)
    assert response.status_code == 201
    data = response.json()
    assert data["author"]["username"] == "author"
    assert data["status"] == "draft"
    assert sorted(tag["name"] for tag in data["tags"]) == ["it", "python"]


def test_create_needs_login(client):
    body = {"title": "Анонс", "content": "Текст"}
    assert client.post("/publications/", json=body).status_code == 401


@pytest.mark.parametrize(
    "changes",
    [{"title": ""}, {"title": "  "}, {"title": "Ну ты Дурак!"}, {"tags": [" "]}],
)
def test_create_validation(client, author, changes):
    body = {"title": "Анонс", "content": "Текст", **changes}
    response = client.post("/publications/", json=body, headers=author)
    assert response.status_code == 422


def test_draft_limit(client, author, make_post):
    posts = [make_post(author) for _ in range(10)]
    body = {"title": "Лишний", "content": "Текст"}
    response = client.post("/publications/", json=body, headers=author)
    assert response.status_code == 400
    client.delete(f"/publications/{posts[0]['id']}", headers=author)
    make_post(author)


def test_read_one_and_404(client, author, make_post):
    post = make_post(author, tags=["анонс"])
    url = f"/publications/{post['id']}"
    data = client.get(url, headers=author).json()
    assert data["tags"][0]["name"] == "анонс"
    response = client.get("/publications/999", headers=author)
    assert response.status_code == 404
    assert response.json() == {"detail": "Публикация не найдена"}


def test_guest_does_not_see_drafts(client, author, editor, make_post):
    post = make_post(author)
    url = f"/publications/{post['id']}"
    assert client.get(url).status_code == 404
    assert client.get("/publications/").json()["total"] == 0
    assert client.get("/publications/feed").json()["items"] == []
    assert (
        client.get("/publications/search", params={"q": "анонс"}).json()["total"] == 0
    )
    client.patch(f"{url}/publish", headers=editor)
    assert client.get(url).status_code == 200
    assert client.get("/publications/published").json()["total"] == 1


def test_put_needs_all_fields(client, author, make_post):
    url = f"/publications/{make_post(author, tags=['анонс'])['id']}"
    assert client.put(url, json={"title": "Новое"}, headers=author).status_code == 422
    data = client.put(url, json=FULL, headers=author).json()
    assert (data["title"], data["tags"]) == ("Новое", [])


def test_patch_changes_only_sent_fields(client, author, make_post):
    post = make_post(author, tags=["анонс"])
    url = f"/publications/{post['id']}"
    data = client.patch(url, json={"title": "Новое"}, headers=author).json()
    assert data["title"] == "Новое"
    assert data["content"] == "Текст"
    assert data["tags"] == post["tags"]
    data = client.patch(url, json={"tags": ["итоги"]}, headers=author).json()
    assert [tag["name"] for tag in data["tags"]] == ["итоги"]
    assert client.patch(url, json={"title": None}, headers=author).status_code == 422


def test_edit_rights(client, author, stranger, admin, make_post):
    url = f"/publications/{make_post(author)['id']}"
    assert client.patch(url, json={"title": "Х"}, headers=stranger).status_code == 403
    assert client.put(url, json=FULL, headers=stranger).status_code == 403
    assert client.patch(url, json={"title": "Х"}, headers=admin).status_code == 200
    missing = client.patch("/publications/999", json={"title": "Х"}, headers=admin)
    assert missing.status_code == 404


def test_publish_flow(client, author, editor, make_post):
    url = f"/publications/{make_post(author)['id']}"
    assert client.patch(f"{url}/publish", headers=author).status_code == 403
    data = client.patch(f"{url}/publish", headers=editor).json()
    assert data["status"] == "published"
    assert data["published_at"]
    assert client.patch(f"{url}/publish", headers=editor).status_code == 400
    assert client.patch(url, json={"title": "Х"}, headers=author).status_code == 403
    assert client.delete(url, headers=author).status_code == 403


def test_delete_and_restore(client, author, stranger, editor, admin, make_post):
    url = f"/publications/{make_post(author)['id']}"
    assert client.delete(url, headers=stranger).status_code == 403
    assert client.delete(url, headers=author).status_code == 204
    assert client.get(url, headers=author).status_code == 404
    assert client.delete(url, headers=author).status_code == 404
    assert client.post(f"{url}/restore", headers=editor).status_code == 403
    assert client.post(f"{url}/restore", headers=admin).status_code == 200
    assert client.get(url, headers=author).status_code == 200
    missing = client.post("/publications/999/restore", headers=admin)
    assert missing.status_code == 404


def test_moderator_deletes_any(client, author, editor, make_post):
    url = f"/publications/{make_post(author)['id']}"
    client.patch(f"{url}/publish", headers=editor)
    assert client.delete(url, headers=editor).status_code == 204


def test_pagination(client, author, make_post):
    for number in range(5):
        make_post(author, title=f"Пост {number}", tags=["а", "б"])
    data = client.get("/publications/?page=2&size=2", headers=author).json()
    assert [len(data["items"]), data["total"], data["pages"]] == [2, 5, 3]
    assert (data["prev_page"], data["next_page"]) == (1, 3)
    last = client.get("/publications/?page=3&size=2", headers=author).json()
    assert len(last["items"]) == 1
    assert last["next_page"] is None
    assert client.get("/publications/?page=0").status_code == 422


def test_filters_and_sorting(client, author, editor, make_post):
    first = make_post(author, title="Б", tags=["итоги"])
    make_post(editor, title="А")
    client.patch(f"/publications/{first['id']}/publish", headers=editor)

    def titles(query):
        data = client.get(f"/publications/?{query}", headers=author).json()
        return [item["title"] for item in data["items"]]

    assert titles("sort_by=title&order=asc") == ["А", "Б"]
    assert titles("sort_by=title&order=desc") == ["Б", "А"]
    assert titles("sort_by=created_at&order=asc") == ["Б", "А"]
    assert titles("status=published") == ["Б"]
    assert titles("tag=итоги") == ["Б"]
    assert titles(f"author_id={first['author']['id']}") == ["Б"]
    assert titles("created_from=2100-01-01T00:00:00Z") == []
    assert len(titles("created_to=2100-01-01T00:00:00Z")) == 2
    assert client.get("/publications/?sort_by=password").status_code == 422


def test_search_ignores_case_and_wildcards(client, author, make_post):
    make_post(author, title="Анонс интенсива")

    def total(q):
        response = client.get("/publications/search", params={"q": q}, headers=author)
        return response.json()["total"]

    assert total("АНОНС") == 1
    assert total("%") == 0


def test_cursor_feed(client, author, make_post):
    ids = [make_post(author)["id"] for _ in range(3)]
    first = client.get("/publications/feed?limit=2", headers=author).json()
    assert [item["id"] for item in first["items"]] == ids[:0:-1]
    cursor = first["next_cursor"]
    second = client.get(f"/publications/feed?limit=2&cursor={cursor}", headers=author)
    assert [item["id"] for item in second.json()["items"]] == ids[:1]
    assert second.json()["next_cursor"] is None


def test_list_uses_two_queries(client, engine, author, editor, make_post):
    for number in range(4):
        post = make_post(author, tags=[f"т{number}", "общая"])
        client.patch(f"/publications/{post['id']}/publish", headers=editor)
    queries = []
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
    data = client.get("/publications/").json()
    assert len(data["items"]) == 4
    assert all(len(item["tags"]) == 2 for item in data["items"])
    assert len(queries) == 2


def test_views_grow_only_for_published(client, author, editor, make_post):
    url = f"/publications/{make_post(author)['id']}"
    assert client.get(url, headers=author).json()["views"] == 0
    published = client.patch(f"{url}/publish", headers=editor).json()
    client.get(url)
    data = client.get(url).json()
    assert data["views"] == 2
    assert data["updated_at"] == published["updated_at"]
