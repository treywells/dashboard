"""python manage.py adduser NAME | passwd NAME | remind | backup | serve"""
import getpass
import os
import secrets
import shutil
import sqlite3
import sys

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
        con.execute("INSERT INTO users(username,password,token) VALUES(?,?,?)",
                    (name, password_hash, secrets.token_urlsafe(24)))


def backup(con, keep=14):
    dest = db.DATA / "backups" / logic.today().isoformat()
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    out = sqlite3.connect(dest / "dashboard.db")
    con.backup(out)
    out.close()
    for name in ("vapid.pem", "secret"):
        if (db.DATA / name).exists():
            shutil.copy2(db.DATA / name, dest / name)
    for old in sorted(dest.parent.iterdir())[:-keep]:
        shutil.rmtree(old)


def main(argv):
    db.init()
    cmd, con = (argv or [""])[0], db.connect()
    if cmd == "adduser" and len(argv) == 2:
        add_user(con, argv[1], ask_password())
    elif cmd == "passwd" and len(argv) == 2:
        with con:
            done = con.execute("UPDATE users SET password=? WHERE username=?", (ask_password(), argv[1])).rowcount
        if not done:
            sys.exit("No such user.")
    elif cmd == "remind":
        push.send_due(con)
    elif cmd == "backup":
        backup(con)
    elif cmd == "serve":
        from waitress import serve
        from app import app
        serve(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8000)))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
