"""Checks a running My Madec backend (and optionally the admin panel) after an update.

Standard library only: run it from any machine that can reach the server.

    python scripts/verify_update.py --api http://HOST:8000
    python scripts/verify_update.py --api http://HOST:8000 --admin http://HOST:8034 \
        --login ADMIN001 --password '...'

With --login/--password it also reads every screen the apps use. It only reads
data; the one write it tries is a password change with a WRONG current password,
which the server must refuse with 400 (an old backend answers 401).
Exit code 0 = everything passed, 1 = something failed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request

results: list[tuple[bool, str]] = []


def call(method: str, url: str, token: str | None = None, body: dict | None = None,
         accept: str = "application/json"):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Accept", accept)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except Exception as error:  # noqa: BLE001 - network problem: report, keep going
        return 0, str(error).encode()


def check(ok: bool, label: str, detail: str = "") -> None:
    results.append((ok, label))
    print(f"[{'OK  ' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail and not ok else ""))


def as_json(raw: bytes):
    try:
        return json.loads(raw)
    except ValueError:
        return None


def items_of(data):
    return data["items"] if isinstance(data, dict) and "items" in data else data


def verify_api(api: str, login: str | None, password: str | None) -> None:
    root = api.rstrip("/")
    base = f"{root}/api/v1"
    status, raw = call("GET", f"{root}/health")
    check(status == 200, "API answers on /health", f"{status} {raw[:100]!r}")
    if status != 200:
        return

    # Protected routes must answer 401 (they exist), never 404 / 500.
    for path in ("/users/me", "/orders/me", "/products/mobile", "/catalog/categories/tree",
                 "/dashboard", "/notifications/unread-count", "/banners"):
        status, _ = call("GET", base + path)
        check(status in (401, 403), f"route exists and is protected: {path}", str(status))

    status, _ = call("POST", f"{base}/auth/login", body={"matricule": "inconnu.test", "password": "x"})
    check(status in (400, 401), "wrong login is refused cleanly", str(status))

    if not (login and password):
        print("(no --login/--password: signed-in checks skipped)")
        return

    status, raw = call("POST", f"{base}/auth/login", body={"matricule": login, "password": password})
    token = (as_json(raw) or {}).get("access_token") if status == 200 else None
    check(bool(token), "sign in with the USER_LOGIN", f"{status} {raw[:120]!r}")
    if not token:
        return

    for path in ("/users/me", "/users/me/plafond", "/dashboard", "/notifications/unread-count",
                 "/catalog/categories/tree", "/catalog/categories", "/banners", "/orders/me",
                 "/products/mobile?page_size=20", "/products/search?q=am", "/payment-methods",
                 "/settings/cash-fee-rate", "/notifications?page_size=5"):
        status, raw = call("GET", base + path, token)
        check(status == 200, f"screen data: {path}", f"{status} {raw[:100]!r}")

    status, raw = call("GET", f"{base}/products/mobile?page_size=100", token)
    products = items_of(as_json(raw)) or []
    check(bool(products), "mobile catalogue is not empty", f"{len(products)} products")
    with_image = next((p for p in products if p.get("image_path") or p.get("image_url")), None)
    if with_image:
        path = with_image.get("image_path") or with_image.get("image_url")
        url = path if path.startswith("http") else root + path
        status, raw = call("GET", url)
        check(status == 200, "a product picture is served", f"{status} {url}")
        check(len(raw) < 1_000_000, "that picture is light (under 1 MB)",
              f"{len(raw) // 1024} KB: run scripts/optimize_uploads.py --apply")

    status, _ = call("POST", f"{base}/auth/change-password", token,
                     {"current_password": "Mauvais-0-mot-de-passe!", "new_password": "Autre-Mot-2-Passe!"})
    check(status == 400, "wrong current password answers 400 (new backend)", f"{status}")


def verify_admin(admin: str) -> None:
    root = admin.rstrip("/")
    status, raw = call("GET", root + "/", accept="text/html")
    html = raw.decode("utf-8", "replace")
    check(status == 200 and 'id="root"' in html, "admin panel page loads", str(status))
    for asset in re.findall(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"', html)[:4]:
        status, _ = call("GET", root + asset)
        check(status == 200, f"admin asset {asset}", str(status))
    status, _ = call("GET", root + "/api/v1/users/me")
    check(status in (401, 403), "admin proxies /api/v1 to the backend", str(status))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="backend root, e.g. http://HOST:8000")
    parser.add_argument("--admin", help="admin panel root, e.g. http://HOST:8034")
    parser.add_argument("--login", help="USER_LOGIN (or matricule) of an account")
    parser.add_argument("--password")
    args = parser.parse_args()

    verify_api(args.api, args.login, args.password)
    if args.admin:
        verify_admin(args.admin)

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    for label in failed:
        print(f"  FAILED: {label}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
