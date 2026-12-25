"""python manage.py adduser NAME | passwd NAME | backup | restore [WHICH] | serve

Only one of these can run at a time: stop the app before using the others.
"""
import getpass
import logging
import os
import secrets
import sys
import threading
import time

from werkzeug.security import generate_password_hash

import db
import logic
import push


def ask_password():
    pw = os.environ.get("NEW_PASSWORD") or getpass.getpass("Password (8+ characters): ")
    if len(pw) < 8:
        sys.exit("Too short.")
    return generate_password_hash(pw)


def add_user(con, name, password_hash):
    if con.execute("SELECT count(*) FROM users").fetchone()[0] >= 2:
        sys.exit("This is a two-person app and both accounts exist.")
    with con:
        con.execute("INSERT INTO users(username,password,token,theme) VALUES(?,?,?,'dark')",
                    (name, password_hash, secrets.token_urlsafe(24)))


def chores():
    """One round of background work: due reminders, unplayed games, then today's backup if there isn't one."""
    con = db.connect()
    try:
        push.send_due(con)
        push.send_games(con)
        today = logic.today().isoformat()
        if not (db.DATA / "backups" / today / "dashboard.db").exists():
            db.backup(con, today)
    finally:
        con.close()


def chores_forever():
    while True:
        try:
            chores()
        except Exception:
            logging.exception("background work failed; trying again shortly")
        time.sleep(30)


def restore(argv):
    if not argv:
        found = sorted(p.parent.name for p in (db.DATA / "backups").glob("*/dashboard.db"))
        sys.exit("Pick one: python manage.py restore WHICH\n" + "\n".join(found or ["(no backups yet)"]))
    if not (db.DATA / "backups" / argv[0] / "dashboard.db").is_file():
        sys.exit("No such backup.")
    print(f"Restored. The previous data is in backups/{db.restore(argv[0])}.")


def main(argv):
    cmd = (argv or [""])[0]
    held = db.lock()
    if not held:
        sys.exit("The app is running. Stop it first (on the server: sudo systemctl stop dashboard).")
    if cmd == "restore":  # before init, which refuses a damaged database
        return restore(argv[1:])
    db.init()
    con = db.connect()
    if cmd == "adduser" and len(argv) == 2:
        add_user(con, argv[1], ask_password())
    elif cmd == "passwd" and len(argv) == 2:
        with con:
            done = con.execute("UPDATE users SET password=? WHERE username=?", (ask_password(), argv[1])).rowcount
        if not done:
            sys.exit("No such user.")
    elif cmd == "backup":
        db.backup(con, logic.today().isoformat())
    elif cmd == "serve":
        con.close()
        from waitress import serve
        from app import app
        threading.Thread(target=chores_forever, daemon=True).start()
        serve(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8000)))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
