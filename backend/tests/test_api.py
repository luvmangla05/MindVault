import os
import tempfile

os.environ["JWT_SECRET"] = "test-only-secret-" * 4
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
os.environ["OPENAI_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
from fastapi.testclient import TestClient
from app.main import app
from app.db import Base, engine
from app.processing import extract

Base.metadata.create_all(engine)


def client(email):
    c = TestClient(app)
    csrf = c.get("/api/v1/auth/csrf").json()["csrf_token"]
    c.headers.update({"Origin": "http://localhost:3000", "X-CSRF-Token": csrf})
    credentials = {"email": email, "password": "long-test-password"}
    assert c.post("/api/v1/auth/register", json=credentials).status_code == 201
    assert c.post("/api/v1/auth/login", json=credentials).status_code == 200
    return c


def test_isolation_and_deletion():
    a, b = client("a@example.com"), client("b@example.com")
    doc = a.post(
        "/api/v1/notes", json={"title": "Private", "body": "Private source"}
    ).json()
    path = "/api/v1/documents/" + doc["id"]
    assert b.get(path).status_code == 404
    assert b.delete(path).status_code == 404
    assert b.get("/api/v1/documents").json() == []
    assert a.delete(path).status_code == 200
    assert a.get(path).status_code == 404


def test_csrf_and_revocation():
    c = client("c@example.com")
    token = c.cookies.get("mv_access")
    assert (
        c.post(
            "/api/v1/notes",
            json={"title": "x", "body": "y"},
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    assert c.post("/api/v1/auth/logout").status_code == 200
    c.cookies.set("mv_access", token)
    assert c.get("/api/v1/users/me").status_code == 401


def test_extraction():
    assert extract("note.txt", b"hello")[0]["text"] == "hello"
    import pytest

    with pytest.raises(ValueError):
        extract("empty.txt", b"")


def test_login_session_duration_uses_session_days(monkeypatch):
    from datetime import datetime, timezone
    import jwt
    from app.config import settings

    assert settings.session_days == 7
    c = TestClient(app)
    csrf = c.get("/api/v1/auth/csrf").json()["csrf_token"]
    c.headers.update({"Origin": "http://localhost:3000", "X-CSRF-Token": csrf})
    credentials = {"email": "session@example.com", "password": "long-test-password"}
    assert c.post("/api/v1/auth/register", json=credentials).status_code == 201

    r = c.post("/api/v1/auth/login", json=credentials)
    assert r.status_code == 200
    assert "max-age=604800" in r.headers["set-cookie"].lower()
    payload = jwt.decode(
        r.cookies["mv_access"],
        settings.jwt_secret,
        algorithms=["HS256"],
        audience="mindvault",
        issuer="mindvault",
    )
    delta = payload["exp"] - datetime.now(timezone.utc).timestamp()
    assert 7 * 86400 - 60 < delta <= 7 * 86400 + 5

    monkeypatch.setattr(settings, "session_days", 2)
    r2 = c.post("/api/v1/auth/login", json=credentials)
    assert r2.status_code == 200
    assert "max-age=172800" in r2.headers["set-cookie"].lower()
    payload2 = jwt.decode(
        r2.cookies["mv_access"],
        settings.jwt_secret,
        algorithms=["HS256"],
        audience="mindvault",
        issuer="mindvault",
    )
    delta2 = payload2["exp"] - datetime.now(timezone.utc).timestamp()
    assert 2 * 86400 - 60 < delta2 <= 2 * 86400 + 5


def test_settings_normalizes_postgres_urls_and_frontend_origin():
    from app.config import Settings

    s1 = Settings(
        _env_file=None,
        jwt_secret="x" * 32,
        database_url="postgres://user:pass@ep-demo.neon.tech/neondb?sslmode=require",
        frontend_origin="https://mindvault.vercel.app/",
    )
    assert (
        s1.database_url
        == "postgresql+psycopg://user:pass@ep-demo.neon.tech/neondb?sslmode=require"
    )
    assert s1.frontend_origin == "https://mindvault.vercel.app"

    s2 = Settings(
        _env_file=None,
        jwt_secret="x" * 32,
        database_url="postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=require",
    )
    assert (
        s2.database_url
        == "postgresql+psycopg://user:pass@ep-demo.neon.tech/neondb?sslmode=require"
    )

    s3 = Settings(
        _env_file=None,
        jwt_secret="x" * 32,
        database_url="sqlite:///./mindvault.db",
    )
    assert s3.database_url == "sqlite:///./mindvault.db"


def test_proxied_vercel_origin_and_csrf(monkeypatch):
    from app.config import settings

    vercel_url = "https://mindvault.vercel.app"
    monkeypatch.setattr(settings, "frontend_origin", vercel_url)
    monkeypatch.setattr(settings, "secure_cookies", True)

    c = TestClient(app, base_url=vercel_url)
    csrf = c.get("/api/v1/auth/csrf").json()["csrf_token"]
    c.headers.update({"Origin": vercel_url, "X-CSRF-Token": csrf})
    creds = {"email": "vercel-proxy@example.com", "password": "long-test-password"}
    assert c.post("/api/v1/auth/register", json=creds).status_code == 201
    login_res = c.post("/api/v1/auth/login", json=creds)
    assert login_res.status_code == 200
    assert "samesite=lax" in login_res.headers["set-cookie"].lower()
    assert "secure" in login_res.headers["set-cookie"].lower()

    assert (
        c.post(
            "/api/v1/notes",
            json={"title": "Proxied", "body": "Works through proxy"},
        ).status_code
        == 201
    )
    assert (
        c.post(
            "/api/v1/notes",
            json={"title": "Blocked", "body": "Bad origin"},
            headers={"Origin": "https://other.vercel.app"},
        ).status_code
        == 403
    )
    assert c.post("/api/v1/auth/logout").status_code == 200
