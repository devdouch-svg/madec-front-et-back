"""Tests the SMTP account the backend will use. Standard library only.

    python scripts/test_smtp.py --host mail.madec.ma --port 465 --user mymadec@madec.ma
    python scripts/test_smtp.py --host mail.madec.ma --port 465 --user mymadec@madec.ma --send-to moi@exemple.com

The password is asked on the keyboard (or read from the SMTP_PASSWORD environment
variable): it is never written anywhere. Without --send-to the script only signs in
and signs out, so no e-mail is sent. Port 465 = SSL, 587 = STARTTLS.
Exit code 0 = it works.
"""
from __future__ import annotations

import argparse
import getpass
import os
import smtplib
import socket
import ssl
import sys
import time
from email.message import EmailMessage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=os.getenv("SMTP_HOST", "mail.madec.ma"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SMTP_PORT", "465")))
    parser.add_argument("--user", default=os.getenv("SMTP_USER"))
    parser.add_argument("--send-to", help="also send one test e-mail to this address")
    args = parser.parse_args()
    if not args.user:
        parser.error("--user (or SMTP_USER) is required")
    password = os.getenv("SMTP_PASSWORD") or getpass.getpass(f"Password of {args.user}: ")

    print(f"Server {args.host}:{args.port} ({'SSL' if args.port != 587 else 'STARTTLS'})")
    try:
        socket.create_connection((args.host, args.port), timeout=10).close()
        print("[OK  ] port reachable from this machine")
    except OSError as error:
        print(f"[FAIL] port unreachable from this machine: {error}")
        print("       (a port can be open only for the VPS address: run this script on the server too)")
        return 1

    context = ssl.create_default_context()
    started = time.time()
    try:
        if args.port == 587:
            server = smtplib.SMTP(args.host, args.port, timeout=20)
            server.starttls(context=context)
        else:
            server = smtplib.SMTP_SSL(args.host, args.port, timeout=20, context=context)
        print(f"[OK  ] TLS handshake and valid certificate ({time.time() - started:.1f}s)")
        server.login(args.user, password)
        print("[OK  ] sign-in accepted")
        if args.send_to:
            message = EmailMessage()
            message["From"], message["To"], message["Subject"] = args.user, args.send_to, "Test SMTP My Madec"
            message.set_content("Test d'envoi depuis scripts/test_smtp.py. Aucune action requise.")
            server.send_message(message)
            print(f"[OK  ] test e-mail sent to {args.send_to}")
        server.quit()
    except smtplib.SMTPAuthenticationError as error:
        print(f"[FAIL] wrong user or password: {error.smtp_code} {error.smtp_error[:120]!r}")
        return 1
    except ssl.SSLCertVerificationError as error:
        print(f"[FAIL] certificate not valid: {error.verify_message}")
        return 1
    except (smtplib.SMTPException, OSError) as error:
        print(f"[FAIL] {type(error).__name__}: {str(error)[:200]}")
        return 1
    print("SMTP works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
