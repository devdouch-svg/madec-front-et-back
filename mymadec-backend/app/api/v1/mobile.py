from __future__ import annotations

import re
from html import escape
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_db
from app.schemas.settings import AppUpdateResponse
from app.services import app_settings

router = APIRouter(prefix="/mobile", tags=["mobile"])

APP_LOGIN_LINK = "mymadec://login"

# Reset tokens are url-safe base64; refuse anything else before it reaches a page.
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{16,200}$")


@router.get("/app-update", response_model=AppUpdateResponse)
def get_app_update(db: Session = Depends(get_db)):
    """Version policy for the mobile app. Public: it is checked before login.

    Edited by an admin with PUT /settings/app-update.
    """
    return AppUpdateResponse(**app_settings.get_app_update(db))


@router.get("/open-reset", response_class=HTMLResponse, include_in_schema=False)
def open_reset_in_app(token: str = Query(..., max_length=200)):
    """Landing page of the password-reset e-mail: opens the mobile app.

    E-mail apps (Gmail...) block custom links such as ``mymadec://``, so the e-mail
    points to this https page, which then hands the token to the app. The code is
    also shown so it can be typed in by hand.
    """
    if not _TOKEN_RE.match(token):
        return HTMLResponse("<p>Lien invalide.</p>", status_code=400)
    app_url = settings.mobile_password_reset_url(token)
    web_url = f"{settings.frontend_base_url}/reset-password?token={quote(token, safe='')}"
    return _landing_page(
        "Réinitialisation du mot de passe",
        app_url,
        f"""<p>Appuyez sur le bouton pour continuer dans l'application My Madec.</p>
<a class="btn" id="open" href="{escape(app_url)}">Ouvrir l'application</a>
<p class="hint">Si rien ne s'ouvre, installez l'application puis copiez ce code dans l'écran « Nouveau mot de passe » :</p>
<code>{escape(token)}</code>
<p style="margin:20px 0 0"><a class="web" href="{escape(web_url)}">Je suis sur ordinateur : continuer sur le site</a></p>""",
    )


@router.get("/open-app", response_class=HTMLResponse, include_in_schema=False)
def open_login_in_app():
    """Landing page of the account e-mails sent to buyers: opens the app sign-in screen."""
    return _landing_page(
        "Connexion à My Madec",
        APP_LOGIN_LINK,
        f"""<p>Appuyez sur le bouton pour vous connecter dans l'application My Madec.</p>
<a class="btn" id="open" href="{APP_LOGIN_LINK}">Ouvrir l'application</a>
<p class="hint">Si rien ne s'ouvre, installez ou mettez à jour l'application, puis ouvrez-la depuis votre téléphone.</p>""",
    )


def _landing_page(title: str, app_url: str, inner_html: str) -> HTMLResponse:
    page = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>My Madec — {escape(title)}</title>
<style>
*{{box-sizing:border-box}}
body{{font-family:Inter,system-ui,-apple-system,"Segoe UI",Arial,sans-serif;background:#f8f8f8;margin:0;padding:24px 16px;color:#212121}}
.card{{max-width:440px;margin:32px auto;background:#fff;border-radius:16px;border:1px solid #e4eff6;overflow:hidden;box-shadow:0 6px 24px rgba(0,87,143,.10)}}
.head{{background:linear-gradient(135deg,#00578f,#40beee);padding:22px 28px;color:#fff}}
.head b{{display:block;font-size:19px;font-weight:700}}
.head span{{display:block;margin-top:4px;font-size:13px;color:#e4eff6}}
.body{{padding:28px;font-size:15px;line-height:1.6}}
h2{{margin:0 0 10px;font-size:20px;color:#0f172a}}
a.btn{{display:block;text-align:center;background:#00578f;color:#fff;text-decoration:none;padding:14px;border-radius:10px;font-weight:600;margin:22px 0}}
a.btn:active{{background:#004a7a}}
.hint{{color:#757575;font-size:13px;margin:0 0 8px}}
code{{display:block;word-break:break-all;background:#e4eff6;color:#00578f;padding:12px 14px;border-radius:8px;font-size:13px}}
a.web{{color:#00578f;font-size:13px}}
.foot{{padding:14px 28px 20px;border-top:1px solid #f1f5f9;font-size:12px;color:#979797}}
</style></head><body><div class="card">
<div class="head"><b>My Madec</b><span>Plateforme de commande professionnelle</span></div>
<div class="body">
<h2>{escape(title)}</h2>
{inner_html}
</div>
<div class="foot">Si vous n'êtes pas à l'origine de cette demande, ignorez cette page.</div>
</div>
<script>setTimeout(function(){{window.location.href=document.getElementById('open').href}},400)</script>
</body></html>"""
    return HTMLResponse(page, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
    })
