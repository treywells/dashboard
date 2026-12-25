"""Couples dashboard: JSON API plus the built React app from ./dist.

Every change posts to /api/... and gets the whole refreshed state back. Privacy is enforced in the SQL
here: anything a person mustn't see never leaves the server.
"""
import json
import os
import random
import secrets
from datetime import date, time, timedelta
from pathlib import Path

from flask import Flask, abort, g, jsonify, request, send_from_directory, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, safe_join

import db
import logic
import push

db.init()
DIST = Path(__file__).parent / "dist"


def secret():
    path = db.DATA / "secret"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text()


app = Flask(__name__, static_folder=None)
app.config.update(SECRET_KEY=secret(), PERMANENT_SESSION_LIFETIME=timedelta(days=365), SESSION_COOKIE_SAMESITE="Lax",
                  # or a poll still in flight at sign-out hands the old cookie back
                  SESSION_REFRESH_EACH_REQUEST=False,
                  SESSION_COOKIE_SECURE=os.environ.get("SECURE_COOKIES") == "1", MAX_CONTENT_LENGTH=64 * 1024)

LISTS = ("date", "movie", "grocery", "todo")
THEMES = ("light", "dark")
PINGS = ("Heading home 🚗", "Thinking of you ❤️", "Need anything from the store? 🛒", "Call me when you can 📞")
QUESTIONS = (
    "What made you smile today?", "What is one thing you'd like to do together this month?",
    "What's a small thing I do that you like?", "If we could leave tomorrow, where would we go?",
    "What are you worried about this week?", "What food are you craving?", "What's a song stuck in your head?",
    "What did you want to be when you were ten?", "What would make this weekend great?",
    "What's something you're proud of lately?", "What's a movie you could rewatch forever?",
    "What can I take off your plate?", "What's your favorite memory of this season?",
    "What's one thing you want to learn?", "When did you last laugh really hard?",
    "What's our next splurge?", "What does a perfect lazy day look like?", "What are you looking forward to?",
    "Which chore do you secretly not mind?", "What's something new we should try?", "What did you appreciate today?",
)


# --- small helpers

def query(sql, *args):
    return g.db.execute(sql, args).fetchall()


def one(sql, *args):
    return g.db.execute(sql, args).fetchone()


def run(sql, *args):
    """Saved when the request succeeds, undone if it fails (see finish and close)."""
    return g.db.execute(sql, args)


def need(sql, *args):
    """Row the current user may touch, else 404 (never reveal that a private row exists)."""
    return one(sql, *args) or abort(404, "That's no longer there.")


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else abort(400, "Bad request.")


def field(name, required=True, limit=500):
    value = body().get(name)
    value = "" if value is None else str(value).strip()
    if len(value) > limit:
        abort(400, f"The {name} is too long.")
    if required and not value:
        abort(400, f"Fill in the {name}.")
    return value


def number(name, lo, hi):
    raw = field(name, required=False).lstrip("$").replace(",", "")
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        abort(400, f"The {name} must be a number.")
    if not lo <= value <= hi:
        abort(400, f"The {name} is out of range.")
    return value


def flag(name):
    return int(body().get(name) is True)


def wanted():
    """The state a button asks for. Never a flip: the other phone may have changed it already."""
    on = body().get("on")
    return int(on) if isinstance(on, bool) else abort(400, "Bad request.")


def url_field(name="url", required=False):
    value = field(name, required, 2000)
    if value and not value.lower().startswith(("http://", "https://")):
        abort(400, "Links must start with http:// or https://")
    return value


def date_value(name):
    try:
        d = date.fromisoformat(field(name))
    except ValueError:
        abort(400, "Pick a valid date.")
    if not 1900 <= d.year <= 2200:
        abort(400, "Pick a valid date.")
    return d


def time_value(name):
    """'HH:MM', or '' if left empty."""
    at = field(name, False)
    try:
        return time.fromisoformat(at).strftime("%H:%M") if at else ""
    except ValueError:
        abort(400, "Pick a valid time.")


def rows(found):
    return [dict(r) for r in found]


# --- requests

@app.before_request
def guard():
    if not request.path.startswith("/api/"):
        return
    g.db = db.connect()
    g.user = one("SELECT * FROM users WHERE id=?", session.get("uid"))
    if request.endpoint == "api_share":
        return
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST":
        sent = request.headers.get("X-CSRF", "")
        if not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
            abort(400, "This page expired. Reload and try again.")
    if not g.user and request.endpoint != "login":
        return jsonify(error="Sign in first.", csrf=session["csrf"]), 401
    if g.user:
        load_people()


def load_people():
    g.me = g.user["id"]
    g.partner = one("SELECT id,username FROM users WHERE id!=?", g.me)


@app.after_request
def finish(response):
    if "db" in g and response.status_code < 400:
        g.db.commit()
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()  # anything not committed is rolled back


@app.errorhandler(HTTPException)
def http_error(e):
    return (jsonify(error=e.description), e.code) if request.path.startswith("/api/") else e


@app.errorhandler(Exception)
def crash(e):
    app.logger.exception("request failed")
    return jsonify(error="Something went wrong. Nothing was changed."), 500


@app.get("/")
@app.get("/<path:path>")
def site(path=""):
    """The React app. Unknown paths get index.html so /calendar works on reload."""
    if path.startswith("api/"):
        abort(404)
    if not (DIST / "index.html").exists():
        return "The app isn't built yet. Run: cd frontend && npm install && npm run build", 503
    full = path and safe_join(str(DIST), path)
    if not (full and os.path.isfile(full)):
        path = "index.html"
    response = send_from_directory(DIST, path)
    # files in assets/ have a hash in their name; everything else must be rechecked
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
    return response


# --- state

def items_state():
    marks = {}
    for r in query("SELECT * FROM marks"):
        marks.setdefault(r["item_id"], {})[r["user_id"]] = {"want": bool(r["want"]), "rating": r["rating"]}
    out = []
    for i in rows(query("SELECT * FROM items WHERE kind!='meal' ORDER BY done, id DESC")):
        m = marks.get(i["id"], {})
        out.append({**i, "marks": m, "match": len(m) == 2 and all(x["want"] for x in m.values())})
    return out


def meals_state():
    votes = {(r["item_id"], r["user_id"]): bool(r["yes"])
             for r in query("SELECT * FROM votes WHERE day=?", logic.today().isoformat())}
    out = []
    for m in rows(query("SELECT * FROM items WHERE kind='meal' ORDER BY title")):
        mine = votes.get((m["id"], g.me))
        theirs = votes.get((m["id"], g.partner["id"])) if g.partner and mine is not None else None
        out.append({**m, "mine": mine, "theirs": theirs, "match": bool(mine and theirs)})
    return out


def visible_events():
    return query("SELECT * FROM events WHERE private=0 OR owner=?", g.me)


def events_state():
    t, out = logic.today(), []
    for e in visible_events():
        base = date.fromisoformat(e["date"])
        nxt = logic.next_occurrence(base, e["repeat"], t)
        due = False
        if e["remind"] is not None and not e["done"]:
            due = (nxt or base) - timedelta(days=e["remind"]) <= t
        out.append({**{k: e[k] for k in ("id", "title", "date", "time", "repeat", "remind")},
                    "mine": e["owner"] == g.me, "private": bool(e["private"]), "countdown": bool(e["countdown"]),
                    "done": bool(e["done"]), "due": due, "next": nxt and nxt.isoformat(),
                    "days": nxt and (nxt - t).days})
    return sorted(out, key=lambda e: (e["done"], e["next"] is None, e["next"] or e["date"], e["time"]))


def games_state():
    t = logic.today()
    people = [g.me] + ([g.partner["id"]] if g.partner else [])
    results, games = query("SELECT * FROM results"), query("SELECT * FROM games ORDER BY id")
    prefs = {p["game_id"]: p for p in query("SELECT * FROM game_prefs WHERE user_id=?", g.me)}
    out = []
    for game in games:
        by_day = {}
        for r in results:
            if r["game_id"] == game["id"]:
                by_day.setdefault(r["day"], {})[r["user_id"]] = r
        wins = {d: logic.winner({u: r["score"] for u, r in day.items()}, game["lower_wins"]) for d, day in by_day.items()}
        recent = [(t - timedelta(days=n)).isoformat() for n in range(13, -1, -1)]
        label = lambda r: logic.fmt_score(game["name"], r["score"])
        pref = prefs.get(game["id"])
        out.append({
            **dict(game), "today": {u: {"label": label(r), "tiles": logic.tiles(game["name"], r["raw"])}
                                    for u, r in by_day.get(t.isoformat(), {}).items()},
            "notify": {"at": pref and pref["remind_at"], "partner": not pref or bool(pref["partner"])},
            "record": {u: sum(w == u for w in wins.values()) for u in people},
            "streak": {u: logic.streak({d for d, day in by_day.items() if u in day}, t) for u in people},
            "recent": [{"day": d, "winner": wins.get(d), "scores": {u: label(r) for u, r in by_day.get(d, {}).items()}}
                       for d in recent]})
    monday, lower = t - timedelta(days=t.weekday()), {x["id"]: x["lower_wins"] for x in games}
    week = {"this": logic.week_wins(results, lower, monday),
            "last": logic.week_wins(results, lower, monday - timedelta(days=7))}
    return out, week


def question_state():
    day = logic.today()
    answers = {r["user_id"]: r["text"] for r in query("SELECT * FROM answers WHERE day=?", day.isoformat())}
    both = len(answers) == 2
    return {"text": QUESTIONS[day.toordinal() % len(QUESTIONS)], "mine": answers.get(g.me),
            "theirs": answers.get(g.partner["id"]) if both else None,
            "waiting": bool(g.partner) and g.partner["id"] in answers and not both}


def state(message=None):
    """Everything the signed-in person may see. Small enough for two people to send whole."""
    games, week = games_state()
    try:
        layout = json.loads(g.user["layout"])
    except ValueError:
        layout = {}
    out = {
        "csrf": session["csrf"], "today": logic.today().isoformat(), "me": {"id": g.me, "name": g.user["username"]},
        "partner": g.partner and {"id": g.partner["id"], "name": g.partner["username"]},
        "theme": g.user["theme"], "remindAt": g.user["remind_at"], "layout": {"order": layout.get("order", []), "hidden": layout.get("hidden", [])},
        "items": items_state(), "meals": meals_state(), "events": events_state(), "games": games, "week": week,
        "gifts": rows(query("SELECT * FROM gifts WHERE kind='gift' AND owner=? ORDER BY bought, id DESC", g.me)),
        # no 'bought' on your own wishes: seeing it would spoil the surprise
        "wishes": rows(query("SELECT id,title,price,url,notes FROM gifts WHERE kind='wish' AND owner=? ORDER BY id DESC", g.me)),
        "theirWishes": rows(query("SELECT * FROM gifts WHERE kind='wish' AND owner!=? ORDER BY bought, id DESC", g.me)),
        "pings": rows(query("SELECT * FROM pings WHERE at>=? ORDER BY id DESC LIMIT 5",
                            (logic.now() - timedelta(days=1)).isoformat())),
        "quick": PINGS, "question": question_state(),
        "house": rows(query("SELECT * FROM info ORDER BY category COLLATE NOCASE, label COLLATE NOCASE")),
        "push": {"key": push.public_key(), "devices": one("SELECT count(*) n FROM subs WHERE user_id=?", g.me)["n"]},
    }
    if message:
        out["message"] = message
    return jsonify(out)


@app.get("/api/state")
def get_state():
    return state()


@app.get("/api/month/<int:year>/<int:month>")
def month(year, month):
    if not (1900 <= year <= 2200 and 1 <= month <= 12):
        abort(400, "Bad month.")
    first, days = date(year, month, 1), {}
    for e in visible_events():
        base = date.fromisoformat(e["date"])
        occ = logic.next_occurrence(base, e["repeat"], first)
        while occ and (occ.year, occ.month) == (year, month):
            days.setdefault(occ.day, []).append(e["id"])
            occ = None if e["repeat"] == "none" else logic.next_occurrence(base, e["repeat"], occ + timedelta(days=1))
    return jsonify(days=days)


# --- account

@app.post("/api/login")
def login():
    user = one("SELECT * FROM users WHERE username=?", field("username"))
    if not user or not check_password_hash(user["password"], field("password")):
        abort(403, "Wrong name or password.")
    session.clear()
    session.permanent = True
    session.update(uid=user["id"], csrf=secrets.token_hex(16))
    g.user = user
    load_people()
    return state()


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.post("/api/layout")
def save_layout():
    data = body()
    for key in ("order", "hidden"):
        if not isinstance(data.get(key), list) or len(data[key]) > 50 or not all(
                isinstance(c, str) and len(c) < 30 for c in data[key]):
            abort(400, "Bad layout.")
    layout = json.dumps({k: data[k] for k in ("order", "hidden")})
    run("UPDATE users SET layout=? WHERE id=?", layout, g.me)
    g.user = one("SELECT * FROM users WHERE id=?", g.me)
    return state()


@app.post("/api/theme")
def set_theme():
    if field("theme") not in THEMES:
        abort(400, "No such theme.")
    run("UPDATE users SET theme=? WHERE id=?", field("theme"), g.me)
    g.user = one("SELECT * FROM users WHERE id=?", g.me)
    return state()


@app.get("/api/token")
def token():
    base = (os.environ.get("APP_URL") or request.url_root).rstrip("/")
    return jsonify(token=g.user["token"], url=base + "/api/share")


@app.post("/api/token")
def new_token():
    run("UPDATE users SET token=? WHERE id=?", secrets.token_urlsafe(24), g.me)
    return state("New token made. Update your Shortcut.")


# --- shared lists and dinner

@app.post("/api/items")
def add_item():
    if field("kind") not in LISTS + ("meal",):
        abort(400, "No such list.")
    run("INSERT INTO items(kind,title,notes) VALUES(?,?,?)", field("kind"), field("title"), field("notes", False, 2000))
    return state()


@app.post("/api/items/<int:id>/<action>")
def item_action(id, action):
    need("SELECT 1 FROM items WHERE id=?", id)
    if action == "edit":
        run("UPDATE items SET title=?, notes=? WHERE id=?", field("title"), field("notes", False, 2000), id)
    elif action == "done":
        run("UPDATE items SET done=? WHERE id=?", wanted(), id)
    elif action == "delete":
        run("DELETE FROM items WHERE id=?", id)
    elif action in ("want", "rate"):
        run("INSERT OR IGNORE INTO marks(item_id,user_id) VALUES(?,?)", id, g.me)
        if action == "want":
            run("UPDATE marks SET want=? WHERE item_id=? AND user_id=?", wanted(), id, g.me)
        else:
            rating = number("rating", 1, 5)
            run("UPDATE marks SET rating=? WHERE item_id=? AND user_id=?", rating and int(rating), id, g.me)
    else:
        abort(404)
    return state()


@app.post("/api/pick/<kind>")
def pick(kind):
    pool = query("SELECT id FROM items WHERE kind=? AND kind IN ('date','movie') AND done=0", kind)
    if not pool:
        abort(400, "Add a few ideas first.")
    return jsonify(id=random.choice(pool)["id"])


@app.post("/api/dinner/<int:id>/<action>")
def dinner_action(id, action):
    meal = need("SELECT * FROM items WHERE id=? AND kind='meal'", id)
    if action in ("yes", "no"):
        day = logic.today().isoformat()
        run("DELETE FROM votes WHERE day<?", day)
        run("INSERT OR REPLACE INTO votes VALUES(?,?,?,?)", id, g.me, day, int(action == "yes"))
        return state()
    if action == "shop":
        have = {r["title"].lower() for r in query("SELECT title FROM items WHERE kind='grocery' AND done=0")}
        new = [x for x in dict.fromkeys(line.strip() for line in meal["notes"].splitlines()) if x and x.lower() not in have]
        for line in new:
            run("INSERT INTO items(kind,title) VALUES('grocery',?)", line)
        return state(f"Added {len(new)} to groceries." if new else "Those are already on the list.")
    abort(404)


# --- gifts and wishlists

def gift_values():
    return field("title"), number("price", 0, 1e9), url_field(), field("notes", False, 2000)


@app.post("/api/gifts")
def add_gift():
    if field("kind") not in ("gift", "wish"):
        abort(400, "No such list.")
    run("INSERT INTO gifts(kind,owner,title,price,url,notes) VALUES(?,?,?,?,?,?)", field("kind"), g.me, *gift_values())
    return state()


@app.post("/api/gifts/<int:id>/<action>")
def gift_action(id, action):
    gift = need("SELECT * FROM gifts WHERE id=? AND (kind='wish' OR owner=?)", id, g.me)
    own = gift["owner"] == g.me
    if action == "bought" and (gift["kind"] == "gift" or not own):
        run("UPDATE gifts SET bought=? WHERE id=?", wanted(), id)
    elif action == "edit" and own:
        run("UPDATE gifts SET title=?, price=?, url=?, notes=? WHERE id=?", *gift_values(), id)
    elif action == "delete" and own:
        run("DELETE FROM gifts WHERE id=?", id)
    elif action == "remind" and gift["kind"] == "gift":
        insert_event(f"Gift: {gift['title']}", date_value("date"), "", "none", 1, 0, 0)
        return state("Private reminder added to your calendar.")
    else:
        abort(404)
    return state()


# --- calendar

def event_values():
    at = time_value("time")
    if field("repeat") not in logic.REPEATS:
        abort(400, "Bad repeat.")
    remind = number("remind", 0, 365)
    return (field("title"), date_value("date"), at, field("repeat"), flag("private"), flag("countdown"),
            None if remind is None else int(remind))


def insert_event(title, day, at, repeat, private, countdown, remind):
    nxt = None if remind is None else logic.first_reminder(day, at, repeat, remind)
    run("INSERT INTO events(owner,title,date,time,repeat,private,countdown,remind,next_remind) VALUES(?,?,?,?,?,?,?,?,?)",
        g.me, title, day.isoformat(), at, repeat, private, countdown, remind, nxt)


@app.post("/api/events")
def add_event():
    insert_event(*event_values())
    return state()


@app.post("/api/events/<int:id>/<action>")
def event_action(id, action):
    e = need("SELECT * FROM events WHERE id=? AND (private=0 OR owner=?)", id, g.me)
    if action == "edit":
        title, day, at, repeat, private, countdown, remind = event_values()
        if e["owner"] != g.me:
            private = e["private"]  # only the creator can make it private
        nxt = e["next_remind"]
        if (day.isoformat(), at, repeat, remind) != (e["date"], e["time"], e["repeat"], e["remind"]):
            nxt = None if remind is None else logic.first_reminder(day, at, repeat, remind)
        run("UPDATE events SET title=?,date=?,time=?,repeat=?,private=?,countdown=?,remind=?,next_remind=? WHERE id=?",
            title, day.isoformat(), at, repeat, private, countdown, remind, nxt, id)
    elif action == "done":
        run("UPDATE events SET done=? WHERE id=?", wanted(), id)
    elif action == "delete":
        run("DELETE FROM events WHERE id=?", id)
    else:
        abort(404)
    return state()


# --- games

def read_result(text):
    """(game row, score, day) from shared text; game is None if the text isn't recognised."""
    try:
        found = logic.parse_result(text, logic.today())
    except ValueError as e:
        abort(422, str(e))
    if not found:
        return None, None, logic.today()
    game = next((x for x in query("SELECT * FROM games") if x["name"].lower() == found["game"].lower()), None)
    return game or abort(422, f"{found['game']} isn't in your games list."), found["score"], found["day"]


announced = set()  # so clearing a score and entering it again isn't news twice; a restart forgets it


def save_result(game, user, score, raw, day):
    """Save a score. The first one for today's puzzle also tells the partner, without giving the score away."""
    key = (game["id"], user["id"], day.isoformat())
    # the insert decides, so a double tap can't count as first twice
    first = run("INSERT OR IGNORE INTO results VALUES(?,?,?,?,?)", *key, score, raw).rowcount
    run("INSERT OR REPLACE INTO results VALUES(?,?,?,?,?)", *key, score, raw)
    if first and day == logic.today() and key not in announced:
        announced.add(key)
        g.db.commit()  # don't hold the database while talking to Apple
        for partner in query("""SELECT id FROM users WHERE id<>? AND NOT EXISTS
                                (SELECT 1 FROM game_prefs WHERE user_id=users.id AND game_id=? AND partner=0)""",
                             user["id"], game["id"]):
            push.send(g.db, partner["id"], user["username"], f"Finished {game['name']}", "/games")
    when = "" if day == logic.today() else f" for {day:%A}"
    return f"{game['name']}: {logic.fmt_score(game['name'], score)} saved{when}."


@app.post("/api/results")
def add_result():
    """Pasted text finds its own game. A typed score, or text we can't read, needs game_id."""
    text, typed = field("text", False, 4000), number("score", 0, 1e9)
    game, score, day = read_result(text) if text else (None, None, logic.today())
    if not game:
        if not body().get("game_id"):
            abort(422, "Couldn't tell which game that is. Open its card and type the score.")
        game = need("SELECT * FROM games WHERE id=?", int(number("game_id", 1, 1e9)))
    return state(save_result(game, g.user, score if typed is None else typed, text, day))


@app.post("/api/games")
def add_game():
    run("INSERT INTO games(name,url,lower_wins) VALUES(?,?,?)",
        field("name", limit=40), url_field(required=True), flag("lower_wins"))
    return state()


@app.post("/api/games/<int:id>/<action>")
def game_action(id, action):
    game = need("SELECT * FROM games WHERE id=?", id)
    if action == "clear":
        run("DELETE FROM results WHERE game_id=? AND user_id=? AND day=?", id, g.me, logic.today().isoformat())
    elif action == "delete":
        run("DELETE FROM games WHERE id=?", id)
    elif action == "notify":
        at = None if body().get("at") is None else time_value("at")
        old = one("SELECT remind_at FROM game_prefs WHERE user_id=? AND game_id=?", g.me, id)
        run("INSERT OR REPLACE INTO game_prefs VALUES(?,?,?,?)", g.me, id, at, flag("partner"))
        if at != (old and old["remind_at"]):
            skip_if_passed(g.user["remind_at"] if at is None else at)
    elif action == "nudge":
        return nudge(game)
    else:
        abort(404)
    return state()


def nudge(game):
    if not g.partner:
        abort(400, "Your partner has no account yet.")
    name = g.partner["username"]
    if one("SELECT 1 FROM results WHERE game_id=? AND user_id=? AND day=?", game["id"], g.partner["id"], logic.today().isoformat()):
        abort(400, f"{name} has already played {game['name']}.")
    if not push.send(g.db, g.partner["id"], g.user["username"], f"Wants you to play {game['name']}", "/games"):
        abort(502, "Sending failed. Try again in a moment.")
    if not one("SELECT 1 FROM subs WHERE user_id=?", g.partner["id"]):  # after sending, which drops expired devices
        abort(400, f"{name} has no device with notifications on.")
    return state(f"Nudged {name}.")


def skip_if_passed(at):
    """A time picked after it has passed starts tomorrow, not in the next 30 seconds."""
    # shortcut: this also drops another reminder still waiting to be sent, mark each game if that ever matters
    now = logic.now()
    if at and at <= f"{now:%H:%M}":
        run("UPDATE users SET reminded=? WHERE id=?", now.isoformat(), g.me)


@app.post("/api/reminder")
def main_reminder():
    """The usual time for "games you haven't played". Empty turns it off."""
    at = time_value("at")
    run("UPDATE users SET remind_at=? WHERE id=?", at or None, g.me)
    if at != g.user["remind_at"]:
        skip_if_passed(at)
    g.user = one("SELECT * FROM users WHERE id=?", g.me)
    return state("Reminder saved." if g.user["remind_at"] else "Reminder turned off.")


@app.post("/api/share")
def api_share():
    """For the iPhone Shortcut: bearer token + the shared text."""
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    user = token and one("SELECT * FROM users WHERE token=?", token)
    if not user:
        return jsonify(message="Bad token."), 401
    data = request.get_json(silent=True)
    text = data.get("text") if isinstance(data, dict) else request.form.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        return jsonify(message="No text received."), 400
    try:
        game, score, day = read_result(text)
    except HTTPException as e:
        return jsonify(message=e.description), e.code
    if not game:
        return jsonify(message="Couldn't tell which game that is."), 422
    return jsonify(message=save_result(game, user, score, text.strip(), day))


# --- extras

@app.post("/api/question")
def answer():
    day = logic.today().isoformat()
    run("DELETE FROM answers WHERE day<?", day)  # no history kept, on purpose
    if len(query("SELECT 1 FROM answers WHERE day=?", day)) == 2:
        abort(400, "Both answers are already in.")
    run("INSERT OR REPLACE INTO answers VALUES(?,?,?)", day, g.me, field("text", limit=1000))
    return state()


@app.post("/api/ping")
def ping():
    text = field("text")
    if text not in PINGS:
        abort(400, "No such ping.")
    run("DELETE FROM pings WHERE at<?", (logic.now() - timedelta(days=1)).isoformat())
    run("INSERT INTO pings(user_id,text,at) VALUES(?,?,?)", g.me, text, logic.now().isoformat())
    g.db.commit()  # don't hold the database while talking to Apple
    if g.partner:
        push.send(g.db, g.partner["id"], g.user["username"], text)
    return state("Sent.")


@app.post("/api/house")
def add_info():
    run("INSERT INTO info(category,label,value) VALUES(?,?,?)", field("category"), field("label"), field("value"))
    return state()


@app.post("/api/house/<int:id>/<action>")
def info_action(id, action):
    need("SELECT 1 FROM info WHERE id=?", id)
    if action == "edit":
        run("UPDATE info SET category=?,label=?,value=? WHERE id=?", field("category"), field("label"), field("value"), id)
    elif action == "delete":
        run("DELETE FROM info WHERE id=?", id)
    else:
        abort(404)
    return state()


# --- push

@app.post("/api/push/subscribe")
def subscribe():
    sub = body()
    # https only: the server will POST to this address
    if not str(sub.get("endpoint", "")).startswith("https://") or not isinstance(sub.get("keys"), dict):
        abort(400, "Bad subscription.")
    run("INSERT OR REPLACE INTO subs VALUES(?,?,?)", sub["endpoint"], g.me, json.dumps(sub))
    return state("Notifications are on for this device.")


@app.post("/api/push/test")
def push_test():
    if not push.send(g.db, g.me, "Test", "Notifications work."):
        abort(502, "Sending failed. Check the server log.")
    if not one("SELECT 1 FROM subs WHERE user_id=?", g.me):  # after sending, which drops expired devices
        abort(400, "No device has notifications on yet.")
    return state("Test sent.")
