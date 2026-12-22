"""Several users may share an e-mail address; user_login stays unique."""
from app.models.user import PasswordResetToken, User
from app.services.auth import create_reset_tokens
from app.services.user import get_user_by_login


def _buyer(db, login, email="shared@madec.ma"):
    user = User(email=email, user_login=login, matricule=login, hashed_password="x",
                role="acheteur", is_active=True)
    db.add(user)
    db.commit()
    return user


def test_two_accounts_can_share_an_email(db):
    _buyer(db, "A.ONE")
    _buyer(db, "B.TWO")
    assert db.query(User).filter(User.email == "shared@madec.ma").count() == 2


def test_shared_email_does_not_pick_a_buyer_at_random(db):
    _buyer(db, "A.ONE")
    _buyer(db, "B.TWO")
    assert get_user_by_login(db, "shared@madec.ma") is None
    assert get_user_by_login(db, "B.TWO").user_login == "B.TWO"


def test_staff_keeps_email_sign_in_when_a_buyer_shares_it(db, admin):
    _buyer(db, "A.ONE", email=admin.email)
    assert get_user_by_login(db, admin.email).id == admin.id


def test_reset_creates_one_code_per_account(db):
    _buyer(db, "A.ONE")
    _buyer(db, "B.TWO")
    result = create_reset_tokens(db, "SHARED@madec.ma")
    assert [u.user_login for u, _ in result] == ["A.ONE", "B.TWO"]
    assert len({token for _, token in result}) == 2


def _request(client, **body):
    r = client.post("/api/v1/auth/reset-password/request", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_shared_email_asks_for_the_login_and_sends_nothing(client, db):
    _buyer(db, "A.ONE")
    _buyer(db, "B.TWO")
    data = _request(client, email="shared@madec.ma", supports_login_prompt=True)
    assert data["requires_login"] is True
    assert db.query(PasswordResetToken).count() == 0


def test_login_selects_a_single_account(client, db):
    _buyer(db, "A.ONE")
    second = _buyer(db, "B.TWO")
    data = _request(client, email="shared@madec.ma", user_login="b.two", supports_login_prompt=True)
    assert data["requires_login"] is False
    assert [t.user_id for t in db.query(PasswordResetToken).all()] == [second.id]


def test_single_account_is_sent_directly(client, db):
    _buyer(db, "A.ONE")
    data = _request(client, email="shared@madec.ma", supports_login_prompt=True)
    assert data["requires_login"] is False
    assert db.query(PasswordResetToken).count() == 1
