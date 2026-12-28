import logging
import os
import time
from unittest.mock import patch

from app import background, config
from tests.test_auth import form


def test_welcome_email_after_registration(client):
    with patch("app.background.send_welcome_email") as send:
        client.post("/users/", json=form())
    send.assert_called_once_with("alina@example.com")


def test_no_email_after_failed_registration(client):
    with patch("app.background.send_welcome_email") as send:
        client.post("/users/", json=form(password="123"))
    send.assert_not_called()


def test_email_is_logged(caplog):
    with caplog.at_level(logging.INFO, logger="poster"):
        background.send_welcome_email("a@example.com")
        background.notify_new_task("b@example.com", "Обложка")
    assert "a@example.com" in caplog.text
    assert "Обложка" in caplog.text


def test_comment_notifies_only_other_people(client, author, stranger, make_post):
    url = f"/publications/{make_post(author)['id']}/comments"
    with patch("app.background.notify_comment") as notify:
        client.post(url, json={"text": "Сам себе"}, headers=author)
        notify.assert_not_called()
        client.post(url, json={"text": "Правка"}, headers=stranger)
    notify.assert_called_once_with("author@example.com", "Анонс", "stranger")


def test_deletion_is_logged(client, author, make_post, caplog):
    post = make_post(author)
    with caplog.at_level(logging.INFO, logger="poster"):
        client.delete(f"/publications/{post['id']}", headers=author)
    assert f"Пользователь author удалил публикацию {post['id']}" in caplog.text


def test_report(client, author, stranger, make_post):
    url = f"/publications/{make_post(author)['id']}/report"
    assert client.post(url, headers=stranger).status_code == 403
    response = client.post(url, headers=author)
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    status_url = f"/report/{response.json()['task_id']}/status"
    report = client.get(status_url, headers=author).json()
    assert report["status"] == "done"
    text = client.get(report["download_url"], headers=author).text
    assert "Название: Анонс" in text
    assert client.get(status_url, headers=stranger).status_code == 404
    assert client.get("/report/nothing/status", headers=author).status_code == 404


def test_report_is_pending_until_task_runs(client, author, make_post):
    url = f"/publications/{make_post(author)['id']}/report"
    with patch("app.background.generate_report"):
        task_id = client.post(url, headers=author).json()["task_id"]
    report = client.get(f"/report/{task_id}/status", headers=author).json()
    assert report == {"task_id": task_id, "status": "pending", "download_url": None}
    download = client.get(f"/report/{task_id}/download", headers=author)
    assert download.status_code == 409


def test_failed_report(client):
    background.reports["x"] = {"status": "pending", "user_id": 1, "path": None}
    background.generate_report("x", 999)
    assert background.reports["x"]["status"] == "failed"


def test_clean_old_reports(client):
    config.REPORTS_DIR.mkdir()
    old = config.REPORTS_DIR / "report_old.txt"
    fresh = config.REPORTS_DIR / "report_new.txt"
    other = config.REPORTS_DIR / "notes.txt"
    for path in (old, fresh, other):
        path.write_text("x")
    long_ago = time.time() - 30 * 86400
    os.utime(old, (long_ago, long_ago))
    os.utime(other, (long_ago, long_ago))
    assert background.clean_old_reports() == 1
    assert not old.exists()
    assert fresh.exists() and other.exists()
