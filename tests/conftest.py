import os
import sys
import tempfile
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp()  # before db is imported
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from werkzeug.security import generate_password_hash

import app as web
import db
import manage


@pytest.fixture
def clients():
    """Two signed-in clients, ann and bo, on a fresh database."""
    (db.DATA / "dashboard.db").unlink(missing_ok=True)
    db.init()
    con = db.connect()
    for name in ("ann", "bo"):
        manage.add_user(con, name, generate_password_hash("password1", method="pbkdf2:sha256:1"))
    con.close()
    out = []
    for name in ("ann", "bo"):
        c = web.app.test_client()
        c.get("/login")
        with c.session_transaction() as s:
            token = s["csrf"]
        c.post("/login", data={"csrf": token, "username": name, "password": "password1"})
        c.get("/")
        with c.session_transaction() as s:
            c.csrf = s["csrf"]
        c.send = lambda to, c=c, **data: c.post(to, data={"csrf": c.csrf, **data})
        out.append(c)
    return out
