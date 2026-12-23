"""Web Push and due reminders."""
import base64
import json
import logging
import os
from datetime import date

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01
from pywebpush import WebPushException, webpush

import db
import logic

# Apple wants a real https: or mailto: contact; set APP_URL to the tailnet address.
CONTACT = os.environ.get("APP_URL") or "https://example.com"


def key_path():
    path = db.DATA / "vapid.pem"
    if not path.exists():
        db.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
        v = Vapid01()
        v.generate_keys()
        v.save_key(str(path))
        path.chmod(0o600)
    return str(path)


def public_key():
    raw = Vapid01.from_file(key_path()).public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def send(con, user_id, title, body, url="/"):
    """Push to all of a user's devices. False only if every attempt failed temporarily (worth retrying)."""
    ok = failed = 0
    for sub in con.execute("SELECT * FROM subs WHERE user_id=?", (user_id,)).fetchall():
        try:
            webpush(json.loads(sub["json"]), json.dumps({"title": title, "body": body, "url": url}),
                    vapid_private_key=key_path(), vapid_claims={"sub": CONTACT}, ttl=86400, timeout=10)
            ok += 1
        except Exception as e:  # network errors are not WebPushException
            if isinstance(e, WebPushException) and e.response is not None and e.response.status_code in (404, 410):
                with con:
                    con.execute("DELETE FROM subs WHERE endpoint=?", (sub["endpoint"],))
            else:
                failed += 1
                logging.warning("push failed: %s", type(e).__name__)
    return bool(ok) or not failed


def send_due(con, now=None):
    now = now or logic.now()
    due = con.execute("SELECT * FROM events WHERE next_remind<=? AND done=0", (now.isoformat(),)).fetchall()
    users = [r["id"] for r in con.execute("SELECT id FROM users")]
    for e in due:
        # private text stays off the lock screen
        body = "You have a private reminder" if e["private"] else e["title"]
        targets = [e["owner"]] if e["private"] else users
        # someone with no device must not count as a success for the other person
        targets = [u for u in targets if con.execute("SELECT 1 FROM subs WHERE user_id=?", (u,)).fetchone()]
        results = [send(con, u, "Reminder", body, "/calendar") for u in targets]
        if results and not any(results):
            continue  # shortcut: retries everyone next run; track per user if duplicates ever show up
        nxt = logic.reminder_after(date.fromisoformat(e["date"]), e["time"], e["repeat"], e["remind"], now)
        with con:
            # the match on next_remind keeps an edit made while sending
            con.execute("UPDATE events SET next_remind=? WHERE id=? AND next_remind=?", (nxt, e["id"], e["next_remind"]))
