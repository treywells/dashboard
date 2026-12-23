"""Couples dashboard: all web routes. Privacy rules are enforced in the SQL here."""
import calendar
import json
import os
import random
import secrets
from datetime import date, time, timedelta
from functools import wraps

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash

import db
import logic
import push

db.init()


def secret():
    path = db.DATA / "secret"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text()


app = Flask(__name__)
app.config.update(SECRET_KEY=secret(), PERMANENT_SESSION_LIFETIME=timedelta(days=365), SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("SECURE_COOKIES") == "1", MAX_CONTENT_LENGTH=64 * 1024)

LISTS = {"date": "Date ideas", "movie": "Movies", "grocery": "Groceries", "todo": "To-do"}
THEMES = ("rose", "ocean", "forest", "night")
CARDS = {"today": "Today", "reminders": "Due reminders", "games": "Games", "countdowns": "Countdowns",
         "pings": "Pings", "question": "Question of the day", "dinner": "Dinner", "lists": "Lists"}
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


def query(sql, *args):
    return g.db.execute(sql, args).fetchall()


def one(sql, *args):
    return g.db.execute(sql, args).fetchone()


def run(sql, *args):
    with g.db:
        return g.db.execute(sql, args)


def need(sql, *args):
    """Row the current user may touch, else 404 (never reveal that a private row exists)."""
    return one(sql, *args) or abort(404)


def field(name, required=True, limit=500):
    value = request.form.get(name, "").strip()
    if len(value) > limit or (required and not value):
        abort(400, f"Check the '{name}' field.")
    return value


def number(name, lo, hi):
    raw = field(name, required=False)
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        abort(400, f"'{name}' must be a number.")
    if not lo <= value <= hi:
        abort(400, f"'{name}' is out of range.")
    return value


def url_field(name="url", required=False):
    value = field(name, required, 2000)
    if value and not value.lower().startswith(("http://", "https://")):
        abort(400, "Links must start with http:// or https://")
    return value


def back(endpoint, **kw):
    return redirect(url_for(endpoint, **kw))


@app.before_request
def guard():
    g.db = db.connect()
    g.user = one("SELECT * FROM users WHERE id=?", session.get("uid"))
    if request.endpoint in ("static", "service_worker", "api_share"):
        return
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST":
        sent = request.form.get("csrf") or request.headers.get("X-CSRF") or ""
        if not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
            abort(400, "This page expired. Reload and try again.")
    if not g.user and request.endpoint != "login":
        return back("login")
    if g.user:
        g.partner = one("SELECT * FROM users WHERE id!=?", g.user["id"])
        g.names = {r["id"]: r["username"] for r in query("SELECT id,username FROM users")}


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()


@app.context_processor
def helpers():
    return {"csrf": session.get("csrf", ""), "fmt_score": logic.fmt_score, "LISTS": LISTS}


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = one("SELECT * FROM users WHERE username=?", field("username"))
        if user and check_password_hash(user["password"], field("password")):
            session.clear()
            session.permanent = True
            session["uid"] = user["id"]
            return back("home")
        flash("Wrong name or password.")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return back("login")


@app.get("/sw.js")
def service_worker():
    return send_from_directory(app.static_folder, "sw.js")


@app.errorhandler(HTTPException)
def error_page(e):
    """The installed iPhone app has no address bar, so every error needs a way home."""
    if request.path.startswith("/static/") or "db" not in g:
        return e
    return render_template("error.html", message=e.description), e.code


# --- data shared by the home page and section pages

def visible_events():
    return query("SELECT * FROM events WHERE private=0 OR owner=?", g.user["id"])


def upcoming(events):
    """(event, next date) for events still ahead, soonest first."""
    t = logic.today()
    pairs = [(e, logic.next_occurrence(date.fromisoformat(e["date"]), e["repeat"], t)) for e in events]
    return sorted([p for p in pairs if p[1] and not p[0]["done"]], key=lambda p: (p[1], p[0]["time"]))


def due_reminders(events):
    t, out = logic.today(), []
    for e in events:
        if e["remind"] is None or e["done"]:
            continue
        base = date.fromisoformat(e["date"])
        occ = base if e["repeat"] == "none" else logic.next_occurrence(base, e["repeat"], t)
        if occ - timedelta(days=e["remind"]) <= t:
            out.append((e, occ))
    return out


def game_cards():
    day = logic.today().isoformat()
    rows = query("SELECT * FROM results")
    cards = []
    for game in query("SELECT * FROM games ORDER BY id"):
        mine = [r for r in rows if r["game_id"] == game["id"]]
        by_day = {}
        for r in mine:
            by_day.setdefault(r["day"], {})[r["user_id"]] = r["score"]
        record = {uid: 0 for uid in g.names}
        for scores in by_day.values():
            w = logic.winner(scores, game["lower_wins"])
            if w:
                record[w] += 1
        cards.append({"game": game, "today": {r["user_id"]: r for r in mine if r["day"] == day}, "record": record,
                      "streak": {uid: logic.streak({r["day"] for r in mine if r["user_id"] == uid}, logic.today())
                                 for uid in g.names}})
    return cards, rows


def weekly(rows):
    lower = {r["id"]: r["lower_wins"] for r in query("SELECT * FROM games")}
    monday = logic.today() - timedelta(days=logic.today().weekday())

    def describe(start):
        wins = logic.week_wins(rows, lower, start)
        if not wins:
            return "no winner yet"
        best = max(wins.values())
        names = [g.names[u] for u, n in wins.items() if n == best]
        return f"{names[0]} ({best} wins)" if len(names) == 1 else f"tie at {best} wins"

    return {"this": describe(monday), "last": describe(monday - timedelta(days=7))}


def question():
    day = logic.today()
    answers = {r["user_id"]: r["text"] for r in query("SELECT * FROM answers WHERE day=?", day.isoformat())}
    both = len(answers) == 2
    return {"text": QUESTIONS[day.toordinal() % len(QUESTIONS)], "mine": answers.get(g.user["id"]),
            "theirs": answers.get(g.partner["id"]) if both and g.partner else None,
            "waiting": bool(g.partner) and g.partner["id"] in answers and not both}


def meals():
    day = logic.today().isoformat()
    votes = {(r["item_id"], r["user_id"]): r["yes"] for r in query("SELECT * FROM votes WHERE day=?", day)}
    out = []
    for m in query("SELECT * FROM items WHERE kind='meal' ORDER BY title"):
        mine = votes.get((m["id"], g.user["id"]))
        theirs = votes.get((m["id"], g.partner["id"])) if g.partner else None
        out.append({"item": m, "mine": mine, "theirs": theirs if mine is not None else None,
                    "match": mine == 1 and theirs == 1})
    return out


def recent_pings():
    since = (logic.now() - timedelta(days=1)).isoformat()
    return query("SELECT * FROM pings WHERE at>=? ORDER BY id DESC LIMIT 5", since)


# --- home and layout

def layout():
    try:
        saved = json.loads(g.user["layout"])
    except ValueError:
        saved = {}
    order = [c for c in saved.get("order", []) if c in CARDS]
    return order + [c for c in CARDS if c not in order], [c for c in saved.get("hidden", []) if c in CARDS]


@app.get("/")
def home():
    events = visible_events()
    cards, rows = game_cards()
    order, hidden = layout()
    t = logic.today()
    ahead = upcoming(events)
    return render_template(
        "home.html", order=order, hidden=hidden, titles=CARDS, now=t,
        todays=[p for p in ahead if p[1] == t], due=due_reminders(events),
        countdowns=[(e, (d - t).days) for e, d in ahead if e["countdown"]],
        games=cards, week=weekly(rows), pings=recent_pings(), quick=PINGS, q=question(),
        matches=[m["item"]["title"] for m in meals() if m["match"]],
        counts={r["kind"]: r["n"] for r in query("SELECT kind,count(*) n FROM items WHERE done=0 GROUP BY kind")})


@app.post("/layout")
def save_layout():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in ("order", "hidden")):
        abort(400)
    clean = {k: [c for c in data[k] if isinstance(c, str) and c in CARDS] for k in ("order", "hidden")}
    run("UPDATE users SET layout=? WHERE id=?", json.dumps(clean), g.user["id"])
    return "", 204


# --- shared lists

@app.get("/lists/<kind>")
def lists(kind):
    if kind not in LISTS:
        abort(404)
    marks = {(r["item_id"], r["user_id"]): r for r in query("SELECT * FROM marks")}
    items = []
    for i in query("SELECT * FROM items WHERE kind=? ORDER BY done, id DESC", kind):
        m = {uid: marks.get((i["id"], uid)) for uid in g.names}
        items.append({"i": i, "marks": m, "match": len(m) == 2 and all(x and x["want"] for x in m.values())})
    picked = None
    if request.args.get("pick"):
        pool = [x for x in items if not x["i"]["done"]]
        picked = random.choice(pool)["i"] if pool else None
    return render_template("lists.html", kind=kind, items=items, picked=picked)


def list_redirect(kind):
    return back("dinner") if kind == "meal" else back("lists", kind=kind)


@app.post("/items")
def add_item():
    kind = field("kind")
    if kind not in LISTS and kind != "meal":
        abort(400)
    run("INSERT INTO items(kind,title,notes) VALUES(?,?,?)", kind, field("title"), field("notes", False, 2000))
    return list_redirect(kind)


@app.post("/items/<int:id>/<action>")
def item_action(id, action):
    item = need("SELECT * FROM items WHERE id=?", id)
    if action == "edit":
        run("UPDATE items SET title=?, notes=? WHERE id=?", field("title"), field("notes", False, 2000), id)
    elif action == "done":
        run("UPDATE items SET done=1-done WHERE id=?", id)
    elif action == "delete":
        run("DELETE FROM items WHERE id=?", id)
    elif action in ("want", "rate"):
        run("INSERT OR IGNORE INTO marks(item_id,user_id) VALUES(?,?)", id, g.user["id"])
        if action == "want":
            run("UPDATE marks SET want=1-want WHERE item_id=? AND user_id=?", id, g.user["id"])
        else:
            rating = number("rating", 1, 5)
            run("UPDATE marks SET rating=? WHERE item_id=? AND user_id=?", rating and int(rating), id, g.user["id"])
    else:
        abort(404)
    return list_redirect(item["kind"])


# --- dinner

@app.get("/dinner")
def dinner():
    return render_template("dinner.html", meals=meals())


@app.post("/dinner/<int:id>/<action>")
def dinner_action(id, action):
    meal = need("SELECT * FROM items WHERE id=? AND kind='meal'", id)
    if action in ("yes", "no"):
        day = logic.today().isoformat()
        run("DELETE FROM votes WHERE day<?", day)
        run("INSERT OR REPLACE INTO votes VALUES(?,?,?,?)", id, g.user["id"], day, int(action == "yes"))
    elif action == "shop":
        have = {r["title"].lower() for r in query("SELECT title FROM items WHERE kind='grocery' AND done=0")}
        for line in dict.fromkeys(x.strip() for x in meal["notes"].splitlines()):
            if line and line.lower() not in have:
                run("INSERT INTO items(kind,title) VALUES('grocery',?)", line)
        flash("Added to the grocery list.")
    else:
        abort(404)
    return back("dinner")


# --- gifts and wishlists

@app.get("/gifts")
def gifts():
    me = g.user["id"]
    return render_template(
        "gifts.html",
        gifts=query("SELECT * FROM gifts WHERE kind='gift' AND owner=? ORDER BY bought, id DESC", me),
        mine=query("SELECT id,title,price,url,notes,kind,owner FROM gifts WHERE kind='wish' AND owner=? ORDER BY id DESC", me),
        theirs=query("SELECT * FROM gifts WHERE kind='wish' AND owner!=? ORDER BY bought, id DESC", me))


def gift_values():
    return field("title"), number("price", 0, 1e9), url_field(), field("notes", False, 2000)


@app.post("/gifts")
def add_gift():
    kind = field("kind")
    if kind not in ("gift", "wish"):
        abort(400)
    run("INSERT INTO gifts(kind,owner,title,price,url,notes) VALUES(?,?,?,?,?,?)", kind, g.user["id"], *gift_values())
    return back("gifts")


@app.post("/gifts/<int:id>/<action>")
def gift_action(id, action):
    me = g.user["id"]
    gift = need("SELECT * FROM gifts WHERE id=? AND (kind='wish' OR owner=?)", id, me)
    own = gift["owner"] == me
    if action == "bought" and (gift["kind"] == "gift" or not own):
        run("UPDATE gifts SET bought=1-bought WHERE id=?", id)
    elif action == "edit" and own:
        run("UPDATE gifts SET title=?, price=?, url=?, notes=? WHERE id=?", *gift_values(), id)
    elif action == "delete" and own:
        run("DELETE FROM gifts WHERE id=?", id)
    elif action == "remind" and gift["kind"] == "gift":
        add_event_row(f"Gift: {gift['title']}", date_value("date"), "", "none", 1, 0, 0)
        flash("Private reminder added to your calendar.")
    else:
        abort(404)
    return back("gifts")


# --- calendar

def date_value(name):
    try:
        d = date.fromisoformat(field(name))
    except ValueError:
        abort(400, "Bad date.")
    if not 1900 <= d.year <= 2200:
        abort(400, "Bad date.")
    return d


def event_values():
    at = field("time", False)
    try:
        at = time.fromisoformat(at).strftime("%H:%M") if at else ""
    except ValueError:
        abort(400, "Bad time.")
    repeat = field("repeat")
    if repeat not in logic.REPEATS:
        abort(400)
    remind = number("remind", 0, 365)
    return (field("title"), date_value("date"), at, repeat, int("private" in request.form),
            int("countdown" in request.form), None if remind is None else int(remind))


def add_event_row(title, day, at, repeat, private, countdown, remind):
    nxt = None if remind is None else logic.first_reminder(day, at, repeat, remind)
    run("INSERT INTO events(owner,title,date,time,repeat,private,countdown,remind,next_remind) VALUES(?,?,?,?,?,?,?,?,?)",
        g.user["id"], title, day.isoformat(), at, repeat, private, countdown, remind, nxt)


@app.get("/calendar")
def calendar_page():
    t = logic.today()
    try:
        year, month = map(int, request.args.get("month", f"{t.year}-{t.month}").split("-"))
        first = date(year, month, 1)
        if not 1900 <= year <= 2200:
            raise ValueError
    except ValueError:
        abort(400, "Bad month.")
    events = visible_events()
    days = {}
    for e in events:
        occ = logic.next_occurrence(date.fromisoformat(e["date"]), e["repeat"], first)
        while occ and (occ.year, occ.month) == (year, month):
            days.setdefault(occ.day, []).append(e)
            occ = None if e["repeat"] == "none" else logic.next_occurrence(
                date.fromisoformat(e["date"]), e["repeat"], occ + timedelta(days=1))
    return render_template("calendar.html", first=first, weeks=calendar.Calendar(6).monthdayscalendar(year, month),
                           days=days, today=t, events=sorted(events, key=lambda e: (e["done"], e["date"])),
                           prev=logic.add_months(first, -1), next=logic.add_months(first, 1))


@app.post("/events")
def add_event():
    add_event_row(*event_values())
    return back("calendar_page")


@app.post("/events/<int:id>/<action>")
def event_action(id, action):
    e = need("SELECT * FROM events WHERE id=? AND (private=0 OR owner=?)", id, g.user["id"])
    if action == "edit":
        title, day, at, repeat, private, countdown, remind = event_values()
        if e["owner"] != g.user["id"]:
            private = e["private"]  # only the creator can make it private
        nxt = e["next_remind"]
        if (day.isoformat(), at, repeat, remind) != (e["date"], e["time"], e["repeat"], e["remind"]):
            nxt = None if remind is None else logic.first_reminder(day, at, repeat, remind)
        run("UPDATE events SET title=?,date=?,time=?,repeat=?,private=?,countdown=?,remind=?,next_remind=? WHERE id=?",
            title, day.isoformat(), at, repeat, private, countdown, remind, nxt, id)
    elif action == "done":
        run("UPDATE events SET done=1-done WHERE id=?", id)
    elif action == "delete":
        run("DELETE FROM events WHERE id=?", id)
    else:
        abort(404)
    return back("calendar_page")


# --- games

@app.get("/games")
def games():
    cards, rows = game_cards()
    return render_template("games.html", games=cards, week=weekly(rows))


def save_result(game_id, user_id, score, raw):
    run("INSERT OR REPLACE INTO results VALUES(?,?,?,?,?)", game_id, user_id, logic.today().isoformat(), score, raw)


@app.post("/games")
def add_game():
    run("INSERT INTO games(name,url,lower_wins) VALUES(?,?,?)",
        field("name", limit=40), url_field(required=True), int("lower_wins" in request.form))
    return back("games")


@app.post("/games/<int:id>/<action>")
def game_action(id, action):
    game = need("SELECT * FROM games WHERE id=?", id)
    if action == "result":
        raw = field("raw", False, 4000)
        typed = number("score", 0, 1e9)
        score = typed if typed is not None else logic.parse_score(game["name"], raw)
        save_result(id, g.user["id"], score, raw)
        flash(f"{game['name']}: saved {logic.fmt_score(game['name'], score)}."
              + ("" if score is not None or not raw else " Couldn't read a score, so type it in if you like."))
    elif action == "clear":
        run("DELETE FROM results WHERE game_id=? AND user_id=? AND day=?", id, g.user["id"], logic.today().isoformat())
    elif action == "delete":
        run("DELETE FROM games WHERE id=?", id)
    else:
        abort(404)
    return back("games")


@app.post("/api/share")
def api_share():
    """For the iPhone Shortcut: bearer token + the shared text."""
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    user = token and one("SELECT * FROM users WHERE token=?", token)
    if not user:
        return jsonify(message="Bad token."), 401
    body = request.get_json(silent=True)
    text = body.get("text") if isinstance(body, dict) else request.form.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        return jsonify(message="No text received."), 400
    games = {r["name"]: r["id"] for r in query("SELECT * FROM games")}
    name = logic.guess_game(games, text)
    if not name:
        return jsonify(message="Couldn't tell which game that is. Paste it on the game's card instead."), 422
    score = logic.parse_score(name, text)
    save_result(games[name], user["id"], score, text.strip())
    return jsonify(message=f"{name}: saved {logic.fmt_score(name, score)}.")


# --- extras

@app.post("/question")
def answer():
    day = logic.today().isoformat()
    run("DELETE FROM answers WHERE day<?", day)  # no history kept, on purpose
    existing = query("SELECT * FROM answers WHERE day=?", day)
    if len(existing) == 2:
        abort(400, "Both answers are already in.")
    run("INSERT OR REPLACE INTO answers VALUES(?,?,?)", day, g.user["id"], field("text", limit=1000))
    return back("home")


@app.post("/ping")
def ping():
    text = field("text")
    if text not in PINGS:
        abort(400)
    run("INSERT INTO pings(user_id,text,at) VALUES(?,?,?)", g.user["id"], text, logic.now().isoformat())
    run("DELETE FROM pings WHERE at<?", (logic.now() - timedelta(days=1)).isoformat())
    if g.partner:
        push.send(g.db, g.partner["id"], g.user["username"], text)
    flash("Sent.")
    return back("home")


@app.get("/house")
def house():
    return render_template("house.html", info=query("SELECT * FROM info ORDER BY category, label"))


@app.post("/house")
def add_info():
    run("INSERT INTO info(category,label,value) VALUES(?,?,?)", field("category"), field("label"), field("value"))
    return back("house")


@app.post("/house/<int:id>/<action>")
def info_action(id, action):
    need("SELECT * FROM info WHERE id=?", id)
    if action == "edit":
        run("UPDATE info SET category=?,label=?,value=? WHERE id=?",
            field("category"), field("label"), field("value"), id)
    elif action == "delete":
        run("DELETE FROM info WHERE id=?", id)
    else:
        abort(404)
    return back("house")


# --- settings and push

@app.get("/settings")
def settings():
    order, hidden = layout()
    share_url = (os.environ.get("APP_URL") or request.url_root).rstrip("/") + "/api/share"
    return render_template("settings.html", themes=THEMES, order=order, hidden=hidden, titles=CARDS,
                           key=push.public_key(), share_url=share_url)


@app.post("/settings/theme")
def set_theme():
    theme = field("theme")
    if theme not in THEMES:
        abort(400)
    run("UPDATE users SET theme=? WHERE id=?", theme, g.user["id"])
    return back("settings")


@app.post("/settings/token")
def new_token():
    run("UPDATE users SET token=? WHERE id=?", secrets.token_urlsafe(24), g.user["id"])
    flash("New token made. Update your Shortcut.")
    return back("settings")


@app.post("/push/subscribe")
def subscribe():
    sub = request.get_json(silent=True)
    endpoint = sub.get("endpoint") if isinstance(sub, dict) else None
    # https only: the server will POST to this address
    if not isinstance(endpoint, str) or not endpoint.startswith("https://") or not isinstance(sub.get("keys"), dict):
        abort(400)
    run("INSERT OR REPLACE INTO subs VALUES(?,?,?)", endpoint, g.user["id"], json.dumps(sub))
    return "", 204


@app.post("/push/test")
def push_test():
    if not one("SELECT 1 FROM subs WHERE user_id=?", g.user["id"]):
        flash("No device has notifications enabled yet.")
    else:
        ok = push.send(g.db, g.user["id"], "Test", "Notifications work.")
        flash("Test sent." if ok else "Sending failed. Check the server log.")
    return back("settings")
