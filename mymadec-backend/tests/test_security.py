"""Regression tests for the security fixes."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.models.user import AuthSession, User
from tests.conftest import auth, make_product, make_user

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
ME = "/api/v1/users/me"


def _tokens(client, user) -> dict:
    r = client.post(LOGIN, json={"matricule": user.matricule, "password": "Test1234!"})
    assert r.status_code == 200, r.json()
    return r.json()


def _refresh(client, token):
    return client.post(REFRESH, json={"refresh_token": token})


class TestSessions:
    def test_logout_revokes_access_and_refresh(self, client, db):
        user = make_user(db, "a@test.com")
        t = _tokens(client, user)
        assert client.post("/api/v1/auth/logout", headers=auth(t["access_token"])).status_code == 200
        assert client.get(ME, headers=auth(t["access_token"])).status_code == 401
        assert _refresh(client, t["refresh_token"]).status_code == 401

    def test_refresh_rotates_and_reuse_revokes_session(self, client, db):
        user = make_user(db, "a@test.com")
        first = _tokens(client, user)
        second = _refresh(client, first["refresh_token"]).json()
        assert second["refresh_token"] != first["refresh_token"]
        # Outside the grace window, replaying the old token is treated as theft.
        db.query(AuthSession).update({AuthSession.rotated_at: None})
        db.commit()
        assert _refresh(client, first["refresh_token"]).status_code == 401
        assert _refresh(client, second["refresh_token"]).status_code == 401
        assert client.get(ME, headers=auth(second["access_token"])).status_code == 401

    def test_concurrent_refresh_within_grace_is_tolerated(self, client, db):
        user = make_user(db, "a@test.com")
        first = _tokens(client, user)
        second = _refresh(client, first["refresh_token"]).json()
        assert _refresh(client, first["refresh_token"]).status_code == 200
        assert _refresh(client, second["refresh_token"]).status_code == 200

    def test_change_password_ends_other_sessions_only(self, client, db):
        user = make_user(db, "a@test.com")
        mine, other = _tokens(client, user), _tokens(client, user)
        r = client.post(
            "/api/v1/auth/change-password",
            headers=auth(mine["access_token"]),
            json={"current_password": "Test1234!", "new_password": "Another1234!"},
        )
        assert r.status_code == 200, r.json()
        assert client.get(ME, headers=auth(mine["access_token"])).status_code == 200
        assert client.get(ME, headers=auth(other["access_token"])).status_code == 401

    def test_admin_reset_ends_all_sessions(self, client, db):
        admin = make_user(db, "adm@test.com", role="admin")
        user = make_user(db, "a@test.com")
        t = _tokens(client, user)
        admin_token = _tokens(client, admin)["access_token"]
        r = client.patch(f"/api/v1/users/{user.id}/reset-password", headers=auth(admin_token))
        assert r.status_code == 200
        assert client.get(ME, headers=auth(t["access_token"])).status_code == 401

    def test_admin_cannot_demote_or_disable_self(self, client, db):
        admin = make_user(db, "adm@test.com", role="admin")
        h = auth(_tokens(client, admin)["access_token"])
        assert client.patch(f"/api/v1/users/{admin.id}/toggle", headers=h).status_code == 400
        r = client.patch(f"/api/v1/users/{admin.id}/role", headers=h, json={"role": "acheteur"})
        assert r.status_code == 400


def test_account_throttled_after_failures(client, db, monkeypatch):
    from limits import parse

    from app.core import rate_limits

    monkeypatch.setattr(rate_limits, "_login_failure_item", parse("3/minute"))
    user = make_user(db, "throttle@test.com")
    for _ in range(3):
        r = client.post(LOGIN, json={"matricule": user.matricule, "password": "wrong"})
        assert r.status_code == 401
    r = client.post(LOGIN, json={"matricule": user.matricule.upper(), "password": "Test1234!"})
    assert r.status_code == 429


def test_rate_limit_still_applies_when_storage_fails(monkeypatch):
    from limits import parse

    from app.core import rate_limits

    def boom(*_):
        raise RuntimeError("redis down")

    monkeypatch.setattr(rate_limits._window, "hit", boom)
    item = parse("1/minute")
    assert rate_limits._call("hit", item, "storage-fail-test") is True
    assert rate_limits._call("hit", item, "storage-fail-test") is False


class TestOrders:
    def _post(self, client, token, key=None, qty=1):
        headers = auth(token)
        if key:
            headers["Idempotency-Key"] = key
        return client.post(
            "/api/v1/orders", headers=headers,
            json={"lines": [{"product_code": "PROD001", "quantity": qty}]},
        )

    def test_same_key_creates_one_order(self, client, db):
        user = make_user(db, "b@test.com", plafond_mensuel=500.0)
        make_product(db)
        token = _tokens(client, user)["access_token"]
        first = self._post(client, token, "key-12345678")
        second = self._post(client, token, "key-12345678")
        assert first.status_code == second.status_code == 201, second.json()
        assert [o["id"] for o in first.json()] == [o["id"] for o in second.json()]
        assert self._post(client, token, "key-12345678", qty=2).status_code == 409

    def test_codes_are_unique(self, client, db):
        user = make_user(db, "b@test.com")
        make_product(db)
        token = _tokens(client, user)["access_token"]
        codes = {self._post(client, token).json()[0]["sorder_code"] for _ in range(3)}
        assert len(codes) == 3
        assert all(c.startswith("SMD_") and c.endswith("_GRP01") for c in codes)


class TestSyncCannotTouchStaff:
    HEADERS = {"Authorization": "Bearer etl-test-token"}

    def _token(self, db):
        from app.core.security import hash_service_token
        from app.models.user import ServiceToken

        db.add(ServiceToken(name="t", token_hash=hash_service_token("etl-test-token")))
        db.commit()

    def test_rejects_admin_role(self, client, db):
        self._token(db)
        r = client.post(
            "/api/v1/sync/users/bulk", headers=self.HEADERS,
            json={"items": [{"matricule": "X1", "role": "admin"}]},
        )
        assert r.status_code == 422
        assert db.query(User).filter(User.matricule == "X1").first() is None

    def test_does_not_modify_existing_admin(self, client, db):
        self._token(db)
        admin = make_user(db, "adm@test.com", role="admin", matricule="ADM1")
        r = client.post(
            "/api/v1/sync/users/bulk", headers=self.HEADERS,
            json={"items": [{"matricule": "ADM1", "email": "evil@example.com"}]},
        )
        assert r.status_code == 200
        db.refresh(admin)
        assert (admin.email, admin.role) == ("adm@test.com", "admin")


@pytest.mark.parametrize("flag", ["DEBUG", "SEED_DEMO"])
def test_debug_flags_rejected_outside_dev(flag):
    with pytest.raises(ValidationError):
        Settings(APP_ENV="staging", SECRET_KEY="x" * 40, **{"DEBUG": False, "SEED_DEMO": False, flag: True})


def test_upload_extension_follows_content_type(client, db, tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    admin = make_user(db, "adm@test.com", role="admin")
    product = make_product(db)
    token = _tokens(client, admin)["access_token"]
    r = client.post(
        f"/api/v1/products/{product.id}/image", headers=auth(token),
        files={"file": ("evil.html", b"\x89PNG\r\n\x1a\n<script>", "image/png")},
    )
    saved = [p.name for p in tmp_path.rglob("*") if p.is_file()]
    assert r.status_code < 300, r.text
    assert saved and all(name.endswith(".png") for name in saved)
