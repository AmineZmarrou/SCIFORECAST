import time

from fastapi.testclient import TestClient

from sciforecast.api.app import create_app
from sciforecast.config import Settings

KEY = {"Authorization": "Bearer test-key"}
UI = {"X-SciForecast": "1"}
ADMIN = {"email": "admin@example.org", "password": "admin-test-123"}
CLIENT = {"email": "client@example.org", "password": "client-test-123"}


def browser(root, token="test-key"):
    settings = Settings(sciforecast_data_dir=root, SCIFORECAST_API_TOKEN=token, _env_file=None)
    return TestClient(create_app(settings), headers=UI)


def test_initialization_and_login(tmp_path):
    assert browser(tmp_path, None).get("/research-sessions").status_code == 401
    c = browser(tmp_path)
    assert c.get("/auth/status").json()["setup_required"]
    assert c.post("/auth/setup", json=ADMIN).status_code == 401
    r = c.post("/auth/setup", headers=KEY, json={**ADMIN, "password": "tooshort"})
    assert r.status_code == 422 and "tooshort" not in r.text
    assert c.post("/auth/setup", headers=KEY, json=ADMIN).status_code == 201
    assert c.post("/auth/setup", headers=KEY, json=CLIENT).status_code == 409
    assert not c.get("/auth/status").json()["setup_required"]
    assert c.get("/auth/me").status_code == 401
    assert c.post("/auth/login", json=CLIENT).status_code == 401
    r = c.post("/auth/login", json=ADMIN)
    assert r.json()["role"] == "admin" and "HttpOnly" in r.headers["set-cookie"]
    other = browser(tmp_path)
    other.cookies.update(c.cookies)
    assert other.get("/auth/me").json()["email"] == ADMIN["email"]
    assert c.post("/auth/logout").status_code == 200
    assert other.get("/auth/me").status_code == 401


def test_client_roles_revocation_and_expiry(tmp_path, monkeypatch):
    admin = browser(tmp_path)
    admin.post("/auth/setup", json=ADMIN, headers=KEY)
    admin.post("/auth/login", json=ADMIN)
    assert admin.post("/auth/clients", json={**CLIENT, "role": "admin"}).status_code == 422
    assert admin.post("/auth/clients", json=CLIENT).status_code == 201
    assert admin.post("/auth/clients", json=CLIENT).status_code == 409
    assert admin.patch("/auth/clients/admin", json={"active": False}).status_code == 404
    client_id = admin.get("/auth/clients").json()[0]["id"]
    c = browser(tmp_path)
    assert c.post("/auth/login", json=CLIENT).json()["role"] == "client"
    assert c.get("/research-sessions").status_code == 200
    for route in ["/auth/clients", "/jobs/missing", "/sessions/missing/report", "/suggestions?q=abc"]:
        assert c.get(route).status_code == 403
    for route in ["/research-sessions", "/sessions/missing/pipeline", "/auth/clients", "/jobs/x/cancel"]:
        assert c.post(route, json={}).status_code == 403
    assert admin.post("/auth/clients", json=CLIENT, headers={"X-SciForecast": ""}).status_code == 403
    assert admin.patch(f"/auth/clients/{client_id}", json={"active": False}).status_code == 200
    assert c.get("/research-sessions").status_code == 401
    assert c.post("/auth/login", json=CLIENT).status_code == 401
    admin.patch(f"/auth/clients/{client_id}", json={"active": True})
    assert c.get("/auth/me").status_code == 401
    assert c.post("/auth/login", json=CLIENT).status_code == 200
    future = time.time() + 9 * 3600
    monkeypatch.setattr(time, "time", lambda: future)
    assert c.get("/auth/me").status_code == 401


def test_password_change_closes_every_session(tmp_path):
    a, b = browser(tmp_path), browser(tmp_path)
    a.post("/auth/setup", json=ADMIN, headers=KEY)
    a.post("/auth/login", json=ADMIN)
    b.post("/auth/login", json=ADMIN)
    password = "a-new-password"
    assert a.post("/auth/password", json={"current": "incorrect-password", "replacement": password}).status_code == 401
    assert a.post("/auth/password", json={"current": ADMIN["password"], "replacement": password}).status_code == 200
    assert b.get("/auth/me").status_code == 401
    assert a.post("/auth/login", json=ADMIN).status_code == 401
    assert a.post("/auth/login", json={**ADMIN, "password": password}).status_code == 200


def test_login_rate_limit_and_recovery(tmp_path, monkeypatch):
    c = browser(tmp_path)
    c.post("/auth/setup", json=ADMIN, headers=KEY)
    for _ in range(5):
        assert c.post("/auth/login", json={**ADMIN, "password": "invalid-password"}).status_code == 401
    assert c.post("/auth/login", json=ADMIN).status_code == 429
    later = time.time() + 301
    monkeypatch.setattr(time, "time", lambda: later)
    assert c.post("/auth/login", json=ADMIN).status_code == 200


def test_self_registration_is_client_only(tmp_path):
    c = browser(tmp_path)
    assert c.post("/auth/register", json=CLIENT).status_code == 403
    assert c.post("/auth/setup", headers=KEY, json=ADMIN).status_code == 201
    assert c.post("/auth/register", json={**CLIENT, "role": "admin"}).status_code == 422
    assert c.post("/auth/register", json={**CLIENT, "password": "short"}).status_code == 422
    result = c.post("/auth/register", json=CLIENT)
    assert result.status_code == 201
    assert result.json() == {"email": CLIENT["email"], "role": "client"}
    assert c.post("/auth/register", json={**CLIENT, "email": CLIENT["email"].upper()}).status_code == 409
    assert c.post("/auth/login", json=CLIENT).json()["role"] == "client"
    assert c.get("/research-sessions").status_code == 200
    assert c.get("/auth/clients").status_code == 403
    assert c.post("/research-sessions", json={}).status_code == 403
    client = c.get("/auth/clients", headers=KEY).json()[0]
    assert client["email"] == CLIENT["email"]
    assert c.patch(f"/auth/clients/{client['id']}", headers=KEY, json={"active": False}).status_code == 200
    assert c.post("/auth/register", json=CLIENT).status_code == 409
    assert c.post("/auth/login", json=CLIENT).status_code == 401
