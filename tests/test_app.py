import json
from datetime import timedelta

import app as web
import db
import logic


def everything(client):
    """Every GET the server has, so a new route can't leak without failing here."""
    out = ""
    for rule in web.app.url_map.iter_rules():
        if "GET" in rule.methods and rule.rule.startswith("/api/"):
            t = logic.today()
            url = rule.rule.replace("<int:year>", str(t.year)).replace("<int:month>", str(t.month))
            assert "<" not in url, f"teach this test about {rule.rule}"
            r = client.get(url)
            assert r.status_code == 200, url
            out += json.dumps(r.json, ensure_ascii=False)
    return out


def row(sql):
    con = db.connect()
    try:
        return con.execute(sql).fetchone()
    finally:
        con.close()


def test_private_things_never_reach_partner(clients):
    ann, bo = clients
    day = logic.today().isoformat()
    ann.send("/gifts", kind="gift", title="SECRETGIFT")
    ann.send("/gifts/1/remind", date=day)
    ann.send("/events", title="SECRETEVENT", date=day, repeat="none", private=True, countdown=True, remind=0)
    assert "SECRETGIFT" in everything(ann) and "SECRETEVENT" in everything(ann)
    seen = everything(bo)
    assert "SECRET" not in seen
    assert bo.get(f"/api/month/{logic.today().year}/{logic.today().month}").json["days"] == {}
    for url in ("/gifts/1/bought", "/gifts/1/edit", "/gifts/1/delete", "/events/1/edit",
                "/events/1/done", "/events/2/delete"):
        assert bo.send(url, title="x", date=day, repeat="none", on=True).status_code == 404, url


def test_no_credentials_in_responses(clients):
    ann, bo = clients
    ann_token, ann_hash = row("SELECT token, password FROM users WHERE username='ann'")
    assert ann_token not in everything(bo) and ann_hash not in everything(ann)


def test_wishlist_owner_never_sees_bought(clients):
    ann, bo = clients
    ann.send("/gifts", kind="wish", title="socks")
    before = ann.state()
    assert "bought" not in before["wishes"][0]
    assert bo.send("/gifts/1/bought", on=True).json["theirWishes"][0]["bought"] == 1
    assert ann.state() == before
    assert ann.send("/gifts/1/bought", on=True).status_code == 404


def test_answers_and_votes_hidden_until_both(clients):
    ann, bo = clients
    ann.send("/question", text="ANNSANSWER")
    assert "ANNSANSWER" not in everything(bo) and bo.state()["question"]["waiting"]
    assert bo.send("/question", text="bo says").json["question"]["theirs"] == "ANNSANSWER"
    ann.send("/items", kind="meal", title="tacos", notes="tortillas\nbeans")
    ann.send("/dinner/1/yes")
    assert bo.state()["meals"][0]["theirs"] is None
    assert bo.send("/dinner/1/yes").json["meals"][0]["match"]
    bo.send("/dinner/1/shop")
    assert "already" in bo.send("/dinner/1/shop").json["message"]
    assert row("SELECT count(*) FROM items WHERE kind='grocery'")[0] == 2


def test_lists_match_pick_and_rate(clients):
    ann, bo = clients
    assert ann.send("/pick/movie").status_code == 400
    ann.send("/items", kind="movie", title="Heat")
    assert not ann.send("/items/1/want", on=True).json["items"][0]["match"]
    bo.send("/items/1/want", on=True)
    item = bo.send("/items/1/rate", rating=4).json["items"][0]
    assert item["match"] and item["marks"]["2"]["rating"] == 4
    assert ann.send("/pick/movie").json["id"] == 1
    ann.send("/ping", text="Heading home 🚗")
    assert bo.state()["pings"][0]["text"].startswith("Heading home")


def test_both_ticking_the_same_thing_keeps_it_ticked(clients):
    ann, bo = clients
    ann.send("/items", kind="grocery", title="milk")
    ann.send("/items/1/done", on=True)
    assert bo.send("/items/1/done", on=True).json["items"][0]["done"] == 1
    assert bo.send("/items/1/done", on=False).json["items"][0]["done"] == 0
    assert bo.send("/items/1/done").status_code == 400


def test_reading_never_reissues_the_sign_in_cookie(clients):
    assert "Set-Cookie" not in clients[0].get("/api/state").headers


def test_events_and_house(clients):
    ann, bo = clients
    today = logic.today()
    e = ann.send("/events", title="Trip", date=today.isoformat(), repeat="monthly", countdown=True, remind=1).json["events"][0]
    assert e["days"] == 0 and e["due"]
    assert bo.get(f"/api/month/{today.year}/{today.month}").json["days"] == {str(today.day): [1]}
    assert bo.send("/events/1/edit", title="Trip!", date=today.isoformat(), repeat="none", private=True).json["events"][0]["private"] is False
    ann.send("/house", category="Sizes", label="Shoes", value="9")
    assert bo.state()["house"][0]["value"] == "9"


def test_games_and_share_api(clients):
    ann, bo = clients
    n = (logic.today() - logic.date(2021, 6, 19)).days
    r = ann.send("/results", text=f"Wordle {n:,} 3/6*\n\n⬛🟨⬛⬛⬛\n🟩🟩🟩🟩🟩")
    assert r.json["message"] == "Wordle: 3/6 saved."
    data = bo.send("/results", text=f"Wordle {n:,} X/6").json
    wordle = data["games"][2]
    assert wordle["today"]["1"]["tiles"][1] == ["🟩"] * 5 and wordle["today"]["2"]["label"] == "X/6"
    assert wordle["record"] == {"1": 1, "2": 0} and data["week"]["this"] == {"1": 1}
    assert "saved for" in ann.send("/results", text=f"Wordle {n - 1:,} 5/6").json["message"]
    assert ann.send("/results", text=f"Wordle {n - 9:,} 5/6").status_code == 422
    assert ann.send("/results", text="hello").status_code == 422
    assert ann.send("/results", game_id=1, score="431").json["games"][0]["today"]["1"]["label"] == "431"

    auth = {"Authorization": f"Bearer {row('SELECT token FROM users WHERE id=2')[0]}"}
    text = f"www.maptap.gg {logic.today():%B} {logic.today().day}\n99🎯 95🏅 100🎯 95🏅 90👑\nFinal score: 949"
    r = web.app.test_client().post("/api/share", json={"text": text}, headers=auth)
    assert r.json["message"] == "MapTap: 949 saved."
    assert ann.state()["games"][1]["today"]["2"]["tiles"] == [["99", "95", "100", "95", "90"]]
    assert bo.post("/api/share", json={"text": text}).status_code == 401
    assert bo.post("/api/share", json={"text": "hello"}, headers=auth).status_code == 422
    assert bo.post("/api/share", json=[1], headers=auth).status_code == 400


def test_partner_hears_once_when_a_game_is_finished(clients, monkeypatch):
    ann, bo = clients
    sent = []
    monkeypatch.setattr(web.push, "send", lambda con, *args: sent.append(args))
    monkeypatch.setattr(web, "announced", set())
    ann.send("/results", game_id=1, score=850)
    ann.send("/results", game_id=1, score=860)  # a correction isn't news
    assert ann.send("/games/1/clear").status_code == 200
    ann.send("/results", game_id=1, score=870)  # nor is clearing it first
    name = ann.state()["games"][0]["name"]
    assert sent == [(2, "ann", f"Finished {name}", "/games")]  # and no score: it would spoil theirs
    day = logic.today() - timedelta(days=1)
    bo.send("/results", text=f"www.maptap.gg {day:%B} {day.day}\n99🎯 95🏅 100🎯 95🏅 90👑\nFinal score: 949")
    assert len(sent) == 1  # yesterday's puzzle
    auth = {"Authorization": f"Bearer {row('SELECT token FROM users WHERE id=2')[0]}"}
    text = f"www.maptap.gg {logic.today():%B} {logic.today().day}\n99🎯 95🏅 100🎯 95🏅 90👑\nFinal score: 949"
    assert web.app.test_client().post("/api/share", json={"text": text}, headers=auth).status_code == 200
    assert sent[1:] == [(1, "bo", "Finished MapTap", "/games")]


def test_game_notification_choices_and_nudge(clients, monkeypatch):
    ann, bo = clients
    sent = []
    monkeypatch.setattr(web.push, "send", lambda con, *args: sent.append(args) or True)
    monkeypatch.setattr(web, "announced", set())
    assert ann.state()["games"][0]["notify"] == {"at": None, "partner": True} and ann.state()["remindAt"] is None
    assert ann.send("/reminder", at="19:30").json["remindAt"] == "19:30"
    assert ann.send("/games/1/notify", at="08:15", partner=False).json["games"][0]["notify"] == {"at": "08:15", "partner": False}
    assert bo.state()["games"][0]["notify"] == {"at": None, "partner": True} and bo.state()["remindAt"] is None
    assert "19:30" not in everything(bo) and "08:15" not in everything(bo)
    assert ann.send("/reminder", at="late").status_code == 400 and ann.state()["remindAt"] == "19:30"
    assert ann.send("/reminder", at="").json["remindAt"] is None

    assert "no device" in ann.send("/games/1/nudge").json["error"]
    bo.send("/push/subscribe", endpoint="https://x/2", keys={})
    assert ann.send("/games/1/nudge").json["message"] == "Nudged bo."
    assert sent.pop() == (2, "ann", "Wants you to play Krillion", "/games")
    sent.clear()
    bo.send("/results", game_id=1, score=5)
    assert sent == []  # ann turned this game off
    bo.send("/results", game_id=2, score=5)
    assert sent == [(1, "bo", "Finished MapTap", "/games")]
    assert "already played" in ann.send("/games/1/nudge").json["error"] and len(sent) == 1
    assert ann.send("/games/1/delete").status_code == 200
    assert row("SELECT count(*) FROM game_prefs")[0] == 0


def test_expired_device_is_not_a_success(clients, monkeypatch):
    ann, bo = clients

    class Gone:
        status_code = 410

    def gone(*args, **kw):
        raise web.push.WebPushException("gone", response=Gone())

    monkeypatch.setattr(web.push, "webpush", gone)
    for c in clients:
        c.send("/push/subscribe", endpoint=f"https://x/{c is bo}", keys={})
    assert "no device" in ann.send("/games/1/nudge").json["error"]
    assert "No device" in ann.send("/push/test").json["error"]
    assert row("SELECT count(*) FROM subs")[0] == 0


def test_bad_input_and_csrf(clients):
    ann, _ = clients
    assert ann.post("/api/items", json={"kind": "todo", "title": "x"}).status_code == 400
    assert ann.send("/gifts", kind="gift", title="x", url="javascript:alert(1)").status_code == 400
    assert "must be a number" in ann.send("/gifts", kind="gift", title="x", price="lots").json["error"]
    assert ann.send("/gifts", kind="gift", title="x", price="$1,200").json["gifts"][0]["price"] == 1200
    assert ann.send("/events", title="x", date="nope", repeat="none").status_code == 400
    assert ann.get("/api/month/2026/13").status_code == 400
    assert ann.send("/push/subscribe", endpoint="http://127.0.0.1", keys={}).status_code == 400
    assert ann.send("/results", game_id=99, score=1).status_code == 404
    stranger = web.app.test_client()
    for rule in web.app.url_map.iter_rules():
        if "GET" in rule.methods and rule.rule.startswith("/api/"):
            assert stranger.get(rule.rule.replace("<int:year>/<int:month>", "2026/1")).status_code == 401


def test_failed_request_saves_nothing(clients, monkeypatch):
    ann, _ = clients
    monkeypatch.setattr(web, "state", lambda *a: 1 / 0)
    assert ann.send("/items", kind="todo", title="half").status_code == 500
    assert row("SELECT count(*) FROM items")[0] == 0


def test_layout_and_theme_saved_per_user(clients):
    ann, bo = clients
    assert ann.send("/layout", order=["games"], hidden=["pings"]).json["layout"]["order"] == ["games"]
    assert ann.send("/theme", theme="light").json["theme"] == "light"
    assert ann.send("/theme", theme="pink").status_code == 400
    assert bo.state()["layout"]["order"] == [] and bo.state()["theme"] == "dark"
