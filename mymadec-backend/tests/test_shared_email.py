"""Several users may share an e-mail address; user_login stays unique."""
from app.models.user import User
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
