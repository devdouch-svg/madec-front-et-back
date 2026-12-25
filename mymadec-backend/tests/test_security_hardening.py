from app.core.config import settings
from app.core.security import generate_service_token, hash_service_token
from app.db import init_db
from app.models.user import ServiceToken, User
from tests.conftest import make_user


def test_debug_alone_never_seeds_demo_accounts(db, monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", True)
    monkeypatch.setattr(settings, "SEED_DEMO", False)
    init_db.seed_database(db)
    assert db.query(User).filter(User.email.like("%@mymadec.test")).count() == 0
    assert init_db._resolve_admin_password() != "Test1234!"


def test_etl_update_keeps_admin_settings(client, db):
    user = make_user(db, "keep@test.com")
    user.user_login, user.payment_mode, user.langue = "KEEP.LOGIN", "carte", "ar"
    plain = generate_service_token()
    db.add(ServiceToken(name="t", token_hash=hash_service_token(plain)))
    db.commit()
    r = client.post(
        "/api/v1/sync/users/bulk",
        json={"items": [{"user_login": "KEEP.LOGIN", "first_name": "New"}]},
        headers={"Authorization": f"Bearer {plain}"},
    )
    assert r.status_code == 200, r.text
    db.refresh(user)
    assert (user.first_name, user.payment_mode, user.langue) == ("New", "carte", "ar")


def test_landing_pages_allow_their_own_style(client, monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    r = client.get("/api/v1/mobile/open-app")
    assert "style-src 'unsafe-inline'" in r.headers["Content-Security-Policy"]
    r = client.get("/health")
    assert r.headers["Content-Security-Policy"] == "default-src 'self'"


def test_failed_logins_count_per_account(client, db, monkeypatch):
    from app.api.v1 import auth

    seen = []
    monkeypatch.setattr(auth, "record_login_failure", seen.append)
    user = make_user(db, "count@test.com")
    user.user_login = "COUNT.ME"
    db.commit()
    for identifier in ("COUNT.ME", "count@test.com"):
        client.post("/api/v1/auth/login", json={"matricule": identifier, "password": "Wrong999!"})
    assert seen.count(f"account-{user.id}") == 2
