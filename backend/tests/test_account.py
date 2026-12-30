import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from sciforecast.api import account_mail
from sciforecast.api.app import create_app
from sciforecast.config import Settings

ADMIN = {"email": "admin@example.org", "password": "admin-test-123"}
CLIENT = {"email": "client@example.org", "password": "client-test-123"}
NEW = {"email": "new@example.org"}
SECRET = "test-only-token"
UI = {"X-SciForecast": "1"}


def browser(root, mail=True):
    settings = Settings(sciforecast_data_dir=root, SCIFORECAST_API_TOKEN=SECRET,
                        SCIFORECAST_SMTP_HOST="smtp.example.org" if mail else None,
                        SCIFORECAST_SMTP_FROM="test@example.org", _env_file=None)
    return TestClient(create_app(settings), headers=UI)


@pytest.fixture
def inbox(monkeypatch):
    messages = []

    def capture(settings, recipient, subject, body):
        messages.append((recipient, body))
        return True

    monkeypatch.setattr(account_mail, "send", capture)
    return messages


@pytest.fixture
def client(tmp_path, inbox):
    c = browser(tmp_path)
    assert c.post("/auth/setup", headers={"Authorization": "Bearer " + SECRET}, json=ADMIN).status_code == 201
    assert c.post("/auth/register", json=CLIENT).status_code == 201
    assert c.post("/auth/login", json=CLIENT).status_code == 200
    return c


def test_profile_migrates_existing_accounts(tmp_path):
    with sqlite3.connect(tmp_path / "accounts.sqlite3") as conn:
        conn.execute("""CREATE TABLE sf_accounts (id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT,
                     active BOOLEAN, failures INTEGER, retry_at INTEGER)""")
        conn.execute("INSERT INTO sf_accounts VALUES ('existing','old@example.org','unused',1,0,0)")
    c = browser(tmp_path)
    c.post("/auth/setup", headers={"Authorization": "Bearer " + SECRET}, json=ADMIN)
    assert c.post("/auth/login", json=ADMIN).json()["first_name"] == ""
    assert c.get("/auth/clients").json()[0]["email"] == "old@example.org"
    names = {"first_name": "  Inès ", "last_name": "El Mansouri"}
    assert c.patch("/auth/profile", json={**names, "role": "client"}).status_code == 422
    assert c.patch("/auth/profile", json=names).json()["first_name"] == "Inès"
    other = browser(tmp_path)
    other.cookies.update(c.cookies)
    assert other.get("/auth/me").json() == {"first_name": "Inès", "last_name": "El Mansouri",
                                           "email": ADMIN["email"], "role": "admin"}
    assert other.post("/auth/reset/request", json=NEW).status_code == 202


def test_email_requires_password_and_new_address_code(client, tmp_path, inbox):
    c = client
    other = browser(tmp_path)
    other.cookies.update(c.cookies)
    request = {**NEW, "password": CLIENT["password"]}
    assert c.post("/auth/email/request", json=ADMIN).status_code == 401
    assert c.post("/auth/email/request", json={**request, "email": ADMIN["email"]}).status_code == 409
    assert not inbox
    assert c.post("/auth/email/request", json=request).status_code == 200
    assert c.get("/auth/me").json()["email"] == CLIENT["email"]
    assert c.post("/auth/email/request", json=request).status_code == 429
    recipient, body = inbox.pop()
    assert recipient == NEW["email"]
    code = body.splitlines()[2]
    assert code.isdigit() and len(code) == 8
    assert c.post("/auth/email/confirm", json={"email": ADMIN["email"], "code": code}).status_code == 400
    assert c.post("/auth/reset/confirm", json={**NEW, "code": code, "replacement": "password-changed"}).status_code == 400
    assert other.post("/auth/email/confirm", json={**NEW, "code": code}).status_code == 200
    assert inbox[0][0] == CLIENT["email"]
    assert c.get("/auth/me").status_code == 401
    assert c.post("/auth/login", json=CLIENT).status_code == 401
    assert c.post("/auth/login", json=request).status_code == 200


def test_reset_private_one_time_revokes_sessions(client, tmp_path, inbox):
    c = browser(tmp_path)
    email = {"email": CLIENT["email"]}
    unknown = c.post("/auth/reset/request", json=NEW)
    assert not inbox
    result = c.post("/auth/reset/request", json=email)
    assert result.status_code == unknown.status_code == 202
    assert result.json() == unknown.json() == {"ok": True}
    c.post("/auth/reset/request", json=email)
    assert len(inbox) == 1
    code = inbox[0][1].splitlines()[2]
    reset = {**email, "code": code, "replacement": "new-secret-password"}
    assert c.post("/auth/reset/confirm", json=reset).status_code == 200
    assert client.get("/auth/me").status_code == 401
    assert c.post("/auth/reset/confirm", json=reset).status_code == 400
    assert c.post("/auth/login", json=CLIENT).status_code == 401
    assert c.post("/auth/login", json={**email, "password": reset["replacement"]}).status_code == 200


def test_reset_expires_and_limits_guesses(client, inbox, monkeypatch):
    email = {"email": CLIENT["email"]}
    now = time.time()
    client.post("/auth/reset/request", json=email)
    code = inbox[-1][1].splitlines()[2]
    reset = {**email, "code": code, "replacement": "new-secret-password"}
    wrong = str((int(code) + 1) % 100_000_000).zfill(8)
    for _ in range(5):
        assert client.post("/auth/reset/confirm", json={**reset, "code": wrong}).status_code == 400
    assert client.post("/auth/reset/confirm", json=reset).status_code == 400
    monkeypatch.setattr(time, "time", lambda: now + 100)
    client.post("/auth/reset/request", json=email)
    reset["code"] = inbox[-1][1].splitlines()[2]
    monkeypatch.setattr(time, "time", lambda: now + 1100)
    assert client.post("/auth/reset/confirm", json=reset).status_code == 400
    assert client.get("/auth/me").status_code == 200


def test_mail_disabled_keeps_credentials(client, tmp_path, inbox):
    c = browser(tmp_path, mail=False)
    c.cookies.update(client.cookies)
    assert c.post("/auth/reset/request", json=NEW).status_code == 503
    assert c.post("/auth/email/request", json={**NEW, "password": CLIENT["password"]}).status_code == 503
    assert not inbox
    assert c.get("/auth/me").json()["email"] == CLIENT["email"]
