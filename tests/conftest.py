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
        csrf = c.get("/api/state").json["csrf"]
        r = c.post("/api/login", json={"username": name, "password": "password1"}, headers={"X-CSRF": csrf})
        c.csrf = r.json["csrf"]
        c.send = lambda to, c=c, **data: c.post("/api" + to, json=data, headers={"X-CSRF": c.csrf})
        c.state = lambda c=c: c.get("/api/state").json
        out.append(c)
    return out
