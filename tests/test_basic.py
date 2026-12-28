import pytest


def test_root(client):
    assert client.get("/").json() == {"message": "Hello World"}


def test_about_and_status(client):
    assert client.get("/about").json()["project"] == "POSTER"
    assert client.get("/status").json()["status"] == "ok"


def test_docs_are_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200


def test_read_item(client):
    response = client.get("/items/5")
    assert response.status_code == 200
    assert response.json() == {"item_id": 5}


def test_read_item_rejects_text(client):
    assert client.get("/items/abc").status_code == 422


@pytest.mark.parametrize("tax, total", [(20, 120), (None, 100)])
def test_item_total(client, tax, total):
    body = {"name": "Стикер", "price": 100, "tax": tax}
    assert client.post("/items/", json=body).json()["total"] == total


def test_cors_header_for_allowed_origin(client):
    response = client.get("/", headers={"Origin": "http://localhost:3000"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_blocks_unknown_origin(client):
    response = client.get("/", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_cors_preflight(client):
    response = client.options(
        "/publications/",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]
