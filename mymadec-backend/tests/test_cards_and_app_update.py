"""Saved cards (last four digits only) and the public mobile app-update policy."""
from __future__ import annotations

from tests.conftest import auth, login

CARD = {"label": "Ma carte", "last4": "4242", "brand": "visa"}


class TestCards:
    def test_requires_login(self, client):
        assert client.get("/api/v1/cards").status_code in (401, 403)
        assert client.post("/api/v1/cards", json=CARD).status_code in (401, 403)

    def test_create_list_and_first_card_is_default(self, client, buyer_token):
        r = client.post("/api/v1/cards", json={**CARD, "is_default": False}, headers=auth(buyer_token))
        assert r.status_code == 201
        body = r.json()
        assert body["last4"] == "4242" and body["brand"] == "visa" and body["is_default"] is True
        listed = client.get("/api/v1/cards", headers=auth(buyer_token)).json()
        assert [c["id"] for c in listed] == [body["id"]]

    def test_only_last_four_digits_are_accepted(self, client, buyer_token):
        for bad in ("4242424242424242", "42", "abcd", "12 34"):
            r = client.post("/api/v1/cards", json={**CARD, "last4": bad}, headers=auth(buyer_token))
            assert r.status_code == 422, bad
        assert client.post("/api/v1/cards", json={**CARD, "brand": "x"}, headers=auth(buyer_token)).status_code == 422

    def test_new_default_replaces_old_one(self, client, buyer_token):
        first = client.post("/api/v1/cards", json=CARD, headers=auth(buyer_token)).json()
        second = client.post("/api/v1/cards", json={**CARD, "last4": "1111"}, headers=auth(buyer_token)).json()
        cards = {c["id"]: c for c in client.get("/api/v1/cards", headers=auth(buyer_token)).json()}
        assert cards[second["id"]]["is_default"] and not cards[first["id"]]["is_default"]
        r = client.put(f"/api/v1/cards/{first['id']}/default", headers=auth(buyer_token))
        assert r.status_code == 200 and r.json()["is_default"] is True
        cards = {c["id"]: c for c in client.get("/api/v1/cards", headers=auth(buyer_token)).json()}
        assert not cards[second["id"]]["is_default"]

    def test_delete_default_promotes_another(self, client, buyer_token):
        a = client.post("/api/v1/cards", json=CARD, headers=auth(buyer_token)).json()
        b = client.post("/api/v1/cards", json={**CARD, "last4": "1111"}, headers=auth(buyer_token)).json()
        assert client.delete(f"/api/v1/cards/{b['id']}", headers=auth(buyer_token)).status_code == 200
        left = client.get("/api/v1/cards", headers=auth(buyer_token)).json()
        assert [c["id"] for c in left] == [a["id"]] and left[0]["is_default"] is True

    def test_cards_are_private_to_their_owner(self, client, buyer_token, db, acheteur2):
        card = client.post("/api/v1/cards", json=CARD, headers=auth(buyer_token)).json()
        other = login(client, acheteur2.matricule)
        assert client.get("/api/v1/cards", headers=auth(other)).json() == []
        assert client.delete(f"/api/v1/cards/{card['id']}", headers=auth(other)).status_code == 404
        assert client.put(f"/api/v1/cards/{card['id']}/default", headers=auth(other)).status_code == 404
        assert len(client.get("/api/v1/cards", headers=auth(buyer_token)).json()) == 1

    def test_limit_of_ten_cards(self, client, buyer_token):
        for i in range(10):
            assert client.post("/api/v1/cards", json={**CARD, "last4": f"{i:04d}"},
                               headers=auth(buyer_token)).status_code == 201
        assert client.post("/api/v1/cards", json=CARD, headers=auth(buyer_token)).status_code == 400


class TestAppUpdate:
    def test_public_with_neutral_defaults(self, client):
        r = client.get("/api/v1/mobile/app-update")
        assert r.status_code == 200
        assert r.json() == {
            "min_version": "0.0.0", "latest_version": "0.0.0", "force_update": False,
            "message_fr": "", "message_ar": "", "play_store_url": "", "app_store_url": "",
        }

    def test_admin_sets_policy_and_app_reads_it(self, client, admin_token):
        r = client.put("/api/v1/settings/app-update", headers=auth(admin_token), json={
            "min_version": "1.0.0", "latest_version": "1.2.0", "force_update": True,
            "message_fr": "Mise à jour requise",
            "play_store_url": "https://play.google.com/store/apps/details?id=com.mymadec.mobile",
        })
        assert r.status_code == 200
        got = client.get("/api/v1/mobile/app-update").json()
        assert got["min_version"] == "1.0.0" and got["latest_version"] == "1.2.0"
        assert got["force_update"] is True and got["message_fr"] == "Mise à jour requise"
        # a partial update keeps the other values
        client.put("/api/v1/settings/app-update", headers=auth(admin_token), json={"force_update": False})
        again = client.get("/api/v1/mobile/app-update").json()
        assert again["force_update"] is False and again["latest_version"] == "1.2.0"

    def test_only_admin_can_change_it_and_values_are_checked(self, client, buyer_token, admin_token):
        assert client.put("/api/v1/settings/app-update", headers=auth(buyer_token),
                          json={"latest_version": "9.9.9"}).status_code == 403
        assert client.put("/api/v1/settings/app-update", headers=auth(admin_token),
                          json={"latest_version": "abc"}).status_code == 422
        assert client.put("/api/v1/settings/app-update", headers=auth(admin_token),
                          json={"play_store_url": "javascript:alert(1)"}).status_code == 422


class TestResetLandingPage:
    TOKEN = "TEST-token_0123456789abcdefghijklmnopqrstuv"

    def test_page_opens_the_app_and_shows_the_code(self, client):
        r = client.get(f"/api/v1/mobile/open-reset?token={self.TOKEN}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        assert f"mymadec://reset-password?token={self.TOKEN}" in r.text
        assert self.TOKEN in r.text and r.headers["cache-control"] == "no-store"

    def test_rejects_tokens_that_are_not_url_safe(self, client):
        for bad in ('"><script>alert(1)</script>aaaaaaaaaaaaaaaa', "short", "a b c d e f g h i j k l"):
            assert client.get("/api/v1/mobile/open-reset", params={"token": bad}).status_code == 400

    def test_email_links_to_the_page_not_the_web_form(self):
        from app.core.config import settings
        url = settings.password_reset_email_url(self.TOKEN)
        assert "/api/v1/mobile/open-reset?token=" in url and "/reset-password?" not in url.split("open-reset")[0]
