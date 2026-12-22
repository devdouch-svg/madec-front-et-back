"""Account e-mails send buyers to the app and staff to the web admin."""
from app.core.config import settings
from app.services import email


def _capture(monkeypatch):
    sent = []
    monkeypatch.setattr(email, "send_email", lambda to, subject, html, *, plain=None: sent.append(html + plain) or True)
    return sent


def test_buyer_account_emails_open_the_app(monkeypatch):
    sent = _capture(monkeypatch)
    email.send_welcome_email("a@b.ma", "A", "x", role="acheteur")
    email.send_admin_password_reset_email("a@b.ma", "A", "x", role="acheteur")
    email.send_password_changed_email("a@b.ma", "A", role="acheteur")
    assert len(sent) == 3
    for content in sent:
        assert "/api/v1/mobile/open-app" in content
        assert f"{settings.frontend_base_url}/login" not in content


def test_staff_account_emails_keep_the_web_login(monkeypatch):
    sent = _capture(monkeypatch)
    email.send_welcome_email("a@b.ma", "A", "x", role="admin")
    assert f"{settings.frontend_base_url}/login" in sent[0]


def test_open_app_page_links_to_the_app(client):
    r = client.get("/api/v1/mobile/open-app")
    assert r.status_code == 200
    assert 'href="mymadec://login"' in r.text
