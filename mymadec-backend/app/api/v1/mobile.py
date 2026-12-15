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
    page = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>My Madec — Réinitialisation</title>
<style>
body{{font-family:system-ui,sans-serif;background:#f1f5f9;margin:0;padding:24px;color:#0f172a}}
.card{{max-width:420px;margin:40px auto;background:#fff;border-radius:16px;padding:28px;box-shadow:0 4px 20px #0001}}
a.btn{{display:block;text-align:center;background:#4f46e5;color:#fff;text-decoration:none;padding:14px;border-radius:10px;font-weight:600;margin:20px 0}}
code{{display:block;word-break:break-all;background:#f1f5f9;padding:10px;border-radius:8px;font-size:13px}}
small,a.web{{color:#64748b;font-size:13px}}
</style></head><body><div class="card">
<h2 style="margin-top:0">Réinitialiser mon mot de passe</h2>
<p>Appuyez sur le bouton pour continuer dans l'application My Madec.</p>
<a class="btn" id="open" href="{escape(app_url)}">Ouvrir l'application</a>
<p><small>Si rien ne s'ouvre, installez l'application puis copiez ce code dans l'écran « Nouveau mot de passe » :</small></p>
<code>{escape(token)}</code>
<p style="margin-top:20px"><a class="web" href="{escape(web_url)}">Je suis sur ordinateur : continuer sur le site</a></p>
</div>
<script>setTimeout(function(){{window.location.href=document.getElementById('open').href}},400)</script>
</body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
