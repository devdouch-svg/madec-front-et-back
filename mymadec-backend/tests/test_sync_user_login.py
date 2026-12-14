"""USER_LOGIN identifies a user; a matricule may be shared (client point 2)."""
from app.models.order import Order
from app.models.user import User
from tests.conftest import make_user


def _sync(client, etl_token, *items):
    return client.post(
        "/api/v1/sync/users/bulk",
        json={"items": list(items)},
        headers={"Authorization": f"Bearer {etl_token}"},
    )


def _item(login, matricule="101918", name="Test"):
    return {"user_login": login, "matricule": matricule, "first_name": name}


def test_shared_matricule_creates_two_accounts(client, db, etl_token):
    r = _sync(client, etl_token, _item("MOHAMED.DIFFAA"), _item("MOHSSINE.RHENNAM"))
    assert r.status_code == 200
    rows = db.query(User).filter(User.matricule == "101918").all()
    assert sorted(u.user_login for u in rows) == ["MOHAMED.DIFFAA", "MOHSSINE.RHENNAM"]


def test_resync_updates_the_account_with_that_login(client, db, etl_token):
    _sync(client, etl_token, _item("A.ONE", name="A"), _item("B.TWO", name="B"))
    _sync(client, etl_token, _item("b.two", name="B2"))
    db.expire_all()
    names = {u.user_login.lower(): u.first_name for u in db.query(User).filter(User.matricule == "101918")}
    assert names == {"a.one": "A", "b.two": "B2"}


def test_legacy_account_with_matricule_as_login_is_claimed(client, db, etl_token):
    old = make_user(db, "old@mymadec.test")
    old.matricule = old.user_login = "102022"
    db.commit()
    _sync(client, etl_token, _item("NAWALE.MORHIR", matricule="102022"))
    db.expire_all()
    assert [(u.id, u.user_login) for u in db.query(User).filter(User.matricule == "102022")] == [
        (old.id, "NAWALE.MORHIR")
    ]


def test_shared_matricule_cannot_be_used_to_log_in(client, db):
    for n, login in enumerate(("A.ONE", "B.TWO")):
        user = make_user(db, f"u{n}@mymadec.test")
        user.matricule, user.user_login = "101918", login
    db.commit()

    def status(identifier):
        return client.post(
            "/api/v1/auth/login", json={"matricule": identifier, "password": "Test1234!"}
        ).status_code

    assert status("101918") == 401
    assert status("B.TWO") == 200


def test_pending_orders_expose_user_login(client, db, etl_token):
    user = make_user(db, "buyer@mymadec.test")
    user.matricule, user.user_login = "101918", "MOHAMED.DIFFAA"
    db.commit()
    db.add(Order(
        sorder_code="SMD_TEST", user_id=user.id, sorder_status="pending", payment_mode="especes",
        amount=1.0, discount_total=0.0, fixedtax=0.0, dueamount=1.0,
    ))
    db.commit()
    r = client.get("/api/v1/sync/orders/pending", headers={"Authorization": f"Bearer {etl_token}"})
    mine = next(o for o in r.json() if o["sorder_code"] == "SMD_TEST")
    assert mine["user_login"] == "MOHAMED.DIFFAA"
