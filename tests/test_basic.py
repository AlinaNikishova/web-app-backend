import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root():
    assert client.get("/").json() == {"message": "Hello World"}


def test_about_and_status():
    assert client.get("/about").json()["project"] == "POSTER"
    assert client.get("/status").json()["status"] == "ok"


def test_read_item():
    response = client.get("/items/5")
    assert response.status_code == 200
    assert response.json() == {"item_id": 5}


def test_read_item_rejects_text():
    assert client.get("/items/abc").status_code == 422


@pytest.mark.parametrize("tax, total", [(20, 120), (None, 100)])
def test_item_total(tax, total):
    body = {"name": "Стикер", "price": 100, "tax": tax}
    assert client.post("/items/", json=body).json()["total"] == total
