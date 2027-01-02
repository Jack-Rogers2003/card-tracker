import json
import logging
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from cardtracker.adapters.inbound.http.app import create_app
from cardtracker.adapters.inbound.http.observability import JsonLogFormatter
from cardtracker.adapters.outbound.persistence.models import Base, CardRow, RefreshTokenRow, SetRow
from cardtracker.adapters.outbound.persistence.repositories import (
    SqlCardRepository,
    SqlRefreshSessionRepository,
    SqlSetRepository,
    SqlUserRepository,
)
from cardtracker.adapters.outbound.security import JwtTokenIssuer
from cardtracker.application.auth import RefreshSessionService
from cardtracker.config import Settings
from cardtracker.domain.errors import EmailAlreadyRegisteredError
from cardtracker.domain.models import Card, CardSet, User


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    database_url = os.environ.get("API_TEST_DATABASE_URL")
    engine = (
        create_engine(database_url, pool_pre_ping=True)
        if database_url
        else create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    )
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            insert(CardRow),
            {
                "id": "en:base1-4",
                "external_id": "base1-4",
                "language": "en",
                "set_id": "base1",
                "name": "Sunspire Stag",
                "number": "4",
            },
        )
    settings = Settings(
        jwt_secret="test-secret-key-that-is-at-least-32-bytes-long",
        local_image_dir=str(tmp_path / "img"),
    )
    try:
        with TestClient(create_app(settings, engine)) as test_client:
            yield test_client
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ok"}
    assert client.get("/health/live").json() == {"status": "ok"}


def test_cards_listing(client: TestClient) -> None:
    page = client.get("/cards", params={"language": "en"}).json()
    assert [c["name"] for c in page["items"]] == ["Sunspire Stag"]
    assert page["next_cursor"] is None


def test_card_search(client: TestClient) -> None:
    assert len(client.get("/cards", params={"q": "sunsp"}).json()["items"]) == 1
    assert client.get("/cards", params={"q": "tide"}).json()["items"] == []


def test_collection_flow(client: TestClient) -> None:
    assert client.get("/collection").status_code == 401
    assert client.get("/collection/progress").status_code == 401
    token = client.post(
        "/auth/register", json={"email": "a@example.com", "password": "password123"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        client.put(
            "/collection/en:base1-4",
            json={
                "status": "have",
                "quantity": 3,
                "variant": "holo",
                "condition": "mint",
                "notes": "Binder page 2",
            },
            headers=headers,
        ).status_code
        == 204
    )
    assert client.get("/collection", headers=headers).json() == [
        {
            "card_id": "en:base1-4",
            "status": "have",
            "quantity": 3,
            "variant": "holo",
            "condition": "mint",
            "notes": "Binder page 2",
        }
    ]
    cards = client.get("/collection/cards", params={"status": "have"}, headers=headers).json()
    assert [(c["name"], c["status"], c["quantity"], c["variant"]) for c in cards] == [
        ("Sunspire Stag", "have", 3, "holo")
    ]
    assert client.get("/collection/cards", params={"status": "want"}, headers=headers).json() == []
    assert client.get("/collection/progress", headers=headers).json() == [
        {
            "language": "en",
            "set_id": "base1",
            "total": 1,
            "have": 1,
            "want": 0,
            "set_name": None,
            "series": None,
            "release_date": None,
        }
    ]
    assert (
        client.put("/collection/missing", json={"status": "want"}, headers=headers).status_code
        == 404
    )


def test_duplicate_register_conflicts(client: TestClient) -> None:
    body = {"email": "b@example.com", "password": "password123"}
    assert client.post("/auth/register", json=body).status_code == 201
    assert client.post("/auth/register", json=body).status_code == 409
    assert client.post("/auth/login", json={**body, "password": "wrongwrong"}).status_code == 401


def test_refresh_tokens_rotate_and_replay_revokes_session(client: TestClient) -> None:
    origin = {"Origin": "http://localhost:5173"}
    response = client.post(
        "/auth/register",
        json={"email": "refresh@example.com", "password": "password123"},
    )
    assert response.status_code == 201
    assert "httponly" in response.headers["set-cookie"].lower()
    original = client.cookies.get("refresh_token")
    assert original is not None

    refreshed = client.post("/auth/refresh", headers=origin)
    assert refreshed.status_code == 200
    assert refreshed.json()["email"] == "refresh@example.com"
    rotated = client.cookies.get("refresh_token")
    assert rotated != original

    client.cookies.set("refresh_token", original)
    replay = client.post("/auth/refresh", headers=origin)
    assert replay.status_code == 401
    assert client.post("/auth/refresh", headers=origin).status_code == 401


def test_collection_is_private_to_each_user(client: TestClient) -> None:
    alice = client.post(
        "/auth/register", json={"email": "alice@example.com", "password": "password123"}
    ).json()["access_token"]
    bob = client.post(
        "/auth/register", json={"email": "bob@example.com", "password": "password123"}
    ).json()["access_token"]
    alice_headers = {"Authorization": f"Bearer {alice}"}
    bob_headers = {"Authorization": f"Bearer {bob}"}

    assert (
        client.put(
            "/collection/en:base1-4",
            json={"status": "have"},
            headers=alice_headers,
        ).status_code
        == 204
    )
    assert client.get("/collection", headers=bob_headers).json() == []
    assert client.get("/collection/cards", headers=bob_headers).json() == []
    assert client.get("/collection/progress", headers=bob_headers).json() == [
        {
            "language": "en",
            "set_id": "base1",
            "total": 1,
            "have": 0,
            "want": 0,
            "set_name": None,
            "series": None,
            "release_date": None,
        }
    ]


def test_auth_normalizes_email_and_logout_checks_origin(client: TestClient) -> None:
    origin = {"Origin": "http://localhost:5173"}
    bad_origin = {"Origin": "https://evil.example"}

    reg = client.post(
        "/auth/register",
        json={"email": "MixedCase@Example.COM", "password": "password123"},
    )
    assert reg.status_code == 201
    assert reg.json()["email"] == "mixedcase@example.com"

    assert client.post("/auth/refresh").status_code == 403
    assert client.post("/auth/refresh", headers=bad_origin).status_code == 403
    assert client.post("/auth/logout").status_code == 403
    assert client.post("/auth/logout", headers=bad_origin).status_code == 403

    logout = client.post("/auth/logout", headers=origin)
    assert logout.status_code == 204
    set_cookie = logout.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert client.post("/auth/refresh", headers=origin).status_code == 401


def test_production_settings_require_strong_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(env="production")
    with pytest.raises(ValidationError):
        Settings(env="production", jwt_secret="too-short")
    valid = Settings(env="production", jwt_secret="x" * 32)
    assert len(valid.jwt_secret) == 32


def test_jwt_includes_iat_and_jti_claims() -> None:
    secret = "test-secret-key-that-is-at-least-32-bytes-long"
    issuer = JwtTokenIssuer(secret, ttl_minutes=15)
    t1 = issuer.issue("user-1")
    t2 = issuer.issue("user-1")
    c1 = jwt.decode(t1, secret, algorithms=["HS256"])
    c2 = jwt.decode(t2, secret, algorithms=["HS256"])
    assert "iat" in c1
    assert "jti" in c1
    assert c1["jti"] != c2["jti"]


def test_expired_refresh_token_does_not_revoke_family() -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            users = SqlUserRepository(session)
            users.add(User(id="u1", email="exp@example.com", password_hash="h"))
            with pytest.raises(EmailAlreadyRegisteredError):
                users.add(User(id="u2", email="exp@example.com", password_hash="h"))

            repo = SqlRefreshSessionRepository(session)
            now = datetime.now(UTC)
            expired_hash = RefreshSessionService._hash("expired")
            active_hash = RefreshSessionService._hash("active")
            session.add(
                RefreshTokenRow(
                    token_hash=expired_hash,
                    family_id="fam-1",
                    user_id="u1",
                    expires_at=now - timedelta(minutes=1),
                )
            )
            session.add(
                RefreshTokenRow(
                    token_hash=active_hash,
                    family_id="fam-1",
                    user_id="u1",
                    expires_at=now + timedelta(days=1),
                )
            )
            session.commit()

            assert repo.rotate(expired_hash, "new-1", now, now + timedelta(days=1)) is None
            assert repo.rotate(active_hash, "new-2", now, now + timedelta(days=1)) == "u1"
    finally:
        engine.dispose()


def test_upsert_many_updates_existing_cards() -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            repo = SqlCardRepository(session)
            repo.upsert_many([])
            repo.upsert_many(
                [Card("en:base1-4", "base1-4", "en", "base1", "Sunspire Stag", "4", None, None)]
            )
            repo.upsert_many(
                [
                    Card(
                        "en:base1-4",
                        "base1-4",
                        "en",
                        "base1",
                        "Sunspire Stag Foil",
                        "4",
                        "cards/en/base1-4.webp",
                        "https://example.com/high.webp",
                    )
                ]
            )
            updated = repo.get("en:base1-4")
            assert updated is not None
            assert updated.name == "Sunspire Stag Foil"
            assert updated.image_path == "cards/en/base1-4.webp"
    finally:
        engine.dispose()


def test_request_id_header_and_json_logging(client: TestClient, caplog) -> None:
    caplog.set_level(logging.INFO, logger="cardtracker.http")

    generated = client.get("/health/live")
    assert generated.status_code == 200
    generated_id = generated.headers["x-request-id"]
    UUID(generated_id)

    custom = client.get("/health/live", headers={"X-Request-ID": "trace-abc_123.4"})
    assert custom.headers["x-request-id"] == "trace-abc_123.4"

    unsafe = client.get("/health/live", headers={"X-Request-ID": "bad header!"})
    assert unsafe.headers["x-request-id"] != "bad header!"
    UUID(unsafe.headers["x-request-id"])

    http_records = [r for r in caplog.records if r.name == "cardtracker.http"]
    assert len(http_records) >= 3
    formatted = json.loads(JsonLogFormatter().format(http_records[1]))
    assert formatted["message"] == "http_request"
    assert formatted["request_id"] == "trace-abc_123.4"
    assert formatted["method"] == "GET"
    assert formatted["path"] == "/health/live"
    assert formatted["status_code"] == 200
    assert isinstance(formatted["duration_ms"], (int, float))


def test_cursor_pagination_and_invalid_cursor(client: TestClient) -> None:
    assert isinstance(client.app, FastAPI)
    engine = client.app.state.session_factory.kw["bind"]
    with engine.begin() as conn:
        conn.execute(
            insert(CardRow),
            [
                {
                    "id": "en:base1-5",
                    "external_id": "base1-5",
                    "language": "en",
                    "set_id": "base1",
                    "name": "Ember Fox",
                    "number": "5",
                },
                {
                    "id": "en:base1-6",
                    "external_id": "base1-6",
                    "language": "en",
                    "set_id": "base1",
                    "name": "Gale Owl",
                    "number": "6",
                },
            ],
        )

    first = client.get("/cards", params={"language": "en", "limit": 2}).json()
    assert len(first["items"]) == 2
    assert first["next_cursor"] is not None

    second = client.get(
        "/cards", params={"language": "en", "limit": 2, "cursor": first["next_cursor"]}
    ).json()
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None

    assert client.get("/cards", params={"cursor": "not-valid-base64"}).status_code == 400


def test_security_headers_metrics_and_rate_limiting(tmp_path) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    settings = Settings(
        jwt_secret="test-secret-key-that-is-at-least-32-bytes-long",
        local_image_dir=str(tmp_path / "img"),
        auth_rate_limit_per_minute=2,
        search_rate_limit_per_minute=2,
    )
    try:
        with TestClient(create_app(settings, engine)) as limited_client:
            live = limited_client.get("/health/live")
            assert live.status_code == 200
            assert "default-src 'none'" in live.headers["content-security-policy"]
            assert live.headers["x-content-type-options"] == "nosniff"
            assert live.headers["x-frame-options"] == "DENY"

            assert limited_client.get("/cards").status_code == 200
            assert limited_client.get("/cards").status_code == 200
            blocked = limited_client.get("/cards")
            assert blocked.status_code == 429
            assert "retry-after" in blocked.headers

            metrics = limited_client.get("/metrics")
            assert metrics.status_code == 200
            assert "http_requests_total" in metrics.text
            assert 'path="/cards"' in metrics.text
    finally:
        engine.dispose()


def test_refresh_token_cleanup_removes_expired_and_old_revoked() -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            SqlUserRepository(session).add(
                User(id="u1", email="clean@example.com", password_hash="h")
            )
            repo = SqlRefreshSessionRepository(session)
            svc = RefreshSessionService(repo)
            now = datetime.now(UTC)
            session.add_all(
                [
                    RefreshTokenRow(
                        token_hash="expired-tok",
                        family_id="f1",
                        user_id="u1",
                        expires_at=now - timedelta(minutes=5),
                    ),
                    RefreshTokenRow(
                        token_hash="old-revoked-tok",
                        family_id="f2",
                        user_id="u1",
                        expires_at=now + timedelta(days=5),
                        revoked_at=now - timedelta(days=10),
                    ),
                    RefreshTokenRow(
                        token_hash="active-tok",
                        family_id="f3",
                        user_id="u1",
                        expires_at=now + timedelta(days=5),
                    ),
                ]
            )
            session.commit()

            deleted = svc.cleanup(retention_days=7)
            assert deleted == 2
            assert session.get(RefreshTokenRow, "active-tok") is not None
    finally:
        engine.dispose()


def test_sets_endpoint_and_browse_status_sort_filters(client: TestClient) -> None:
    assert isinstance(client.app, FastAPI)
    engine = client.app.state.session_factory.kw["bind"]
    with Session(engine) as session:
        SqlSetRepository(session).upsert_many(
            [
                CardSet(
                    id="en:base1",
                    external_id="base1",
                    language="en",
                    name="Base Set",
                    series="Classic",
                    release_date="1999-01-09",
                ),
                CardSet(
                    id="en:base2",
                    external_id="base2",
                    language="en",
                    name="Jungle",
                    series="Classic",
                    release_date="1999-06-16",
                ),
            ]
        )
        SqlCardRepository(session).upsert_many(
            [
                Card("en:base2-1", "base2-1", "en", "base2", "Aero Lynx", "1"),
                Card("en:base1-2", "base1-2", "en", "base1", "Zephyr Moth", "2"),
            ]
        )

    sets = client.get("/sets", params={"language": "en"}).json()
    assert [(s["external_id"], s["name"], s["series"]) for s in sets] == [
        ("base1", "Base Set", "Classic"),
        ("base2", "Jungle", "Classic"),
    ]

    by_name = client.get("/cards", params={"language": "en", "sort": "name", "limit": 2}).json()
    assert [c["name"] for c in by_name["items"]] == ["Aero Lynx", "Sunspire Stag"]
    page2 = client.get(
        "/cards",
        params={"language": "en", "sort": "name", "limit": 2, "cursor": by_name["next_cursor"]},
    ).json()
    assert [c["name"] for c in page2["items"]] == ["Zephyr Moth"]

    token = client.post(
        "/auth/register", json={"email": "filter@example.com", "password": "password123"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.put("/collection/en:base1-4", json={"status": "have"}, headers=headers)
    client.put("/collection/en:base2-1", json={"status": "want"}, headers=headers)

    owned = client.get("/cards", params={"status": "have"}, headers=headers).json()["items"]
    assert [c["id"] for c in owned] == ["en:base1-4"]
    wanted = client.get("/cards", params={"status": "want"}, headers=headers).json()["items"]
    assert [c["id"] for c in wanted] == ["en:base2-1"]
    unowned = client.get("/cards", params={"status": "unowned"}, headers=headers).json()["items"]
    assert [c["id"] for c in unowned] == ["en:base1-2"]

    progress = client.get("/collection/progress", headers=headers).json()
    base1 = next(p for p in progress if p["set_id"] == "base1")
    assert base1["set_name"] == "Base Set"
    assert base1["series"] == "Classic"
    assert base1["release_date"] == "1999-01-09"
    assert SetRow.__tablename__ == "sets"


def test_collection_import_export_and_account_lifecycle(client: TestClient) -> None:
    origin = {"Origin": "http://localhost:5173"}
    reg = client.post(
        "/auth/register", json={"email": "acct@example.com", "password": "password123"}
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    imported = client.post(
        "/collection/import",
        json={
            "entries": [
                {"card_id": "en:base1-4", "status": "have"},
                {"card_id": "en:missing-1", "status": "want"},
            ]
        },
        headers=headers,
    )
    assert imported.status_code == 200
    assert imported.json() == {"imported": 1, "skipped": 1}

    exported_json = client.get("/collection/export", params={"format": "json"}, headers=headers)
    assert exported_json.status_code == 200
    assert exported_json.json() == [
        {
            "card_id": "en:base1-4",
            "status": "have",
            "quantity": 1,
            "variant": "normal",
            "condition": "near_mint",
            "notes": None,
        }
    ]

    exported_csv = client.get("/collection/export", params={"format": "csv"}, headers=headers)
    assert exported_csv.status_code == 200
    assert "card_id,status,quantity,variant,condition,notes" in exported_csv.text
    assert "en:base1-4,have,1,normal,near_mint," in exported_csv.text

    # Change password revokes existing refresh session and updates credentials
    assert (
        client.post(
            "/auth/password",
            json={"current_password": "wrong", "new_password": "newpassword123"},
            headers=headers,
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/password",
            json={"current_password": "password123", "new_password": "newpassword123"},
            headers=headers,
        ).status_code
        == 204
    )
    assert client.post("/auth/refresh", headers=origin).status_code == 401

    # Password reset request + confirm
    reset_req = client.post("/auth/password/reset-request", json={"email": "acct@example.com"})
    assert reset_req.status_code == 202
    reset_token = reset_req.json()["reset_token"]
    assert reset_token
    assert (
        client.post(
            "/auth/password/reset",
            json={"token": reset_token, "new_password": "resetpassword123"},
        ).status_code
        == 204
    )
    # Reusing a consumed reset token fails
    assert (
        client.post(
            "/auth/password/reset",
            json={"token": reset_token, "new_password": "anotherpassword123"},
        ).status_code
        == 400
    )

    # Log in with reset password and delete account
    login = client.post(
        "/auth/login", json={"email": "acct@example.com", "password": "resetpassword123"}
    )
    assert login.status_code == 200
    new_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (
        client.request(
            "DELETE", "/auth/me", json={"password": "wrong"}, headers=new_headers
        ).status_code
        == 401
    )
    assert (
        client.request(
            "DELETE", "/auth/me", json={"password": "resetpassword123"}, headers=new_headers
        ).status_code
        == 204
    )
    assert (
        client.post(
            "/auth/login", json={"email": "acct@example.com", "password": "resetpassword123"}
        ).status_code
        == 401
    )
