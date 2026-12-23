from datetime import timedelta

import db
import logic

PAGES = ["/", "/lists/date", "/lists/movie", "/lists/grocery", "/lists/todo", "/dinner",
         "/calendar", "/games", "/gifts", "/house", "/settings"]


def everything(client):
    out = ""
    for page in PAGES:
        r = client.get(page)
        assert r.status_code == 200, page
        out += r.text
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
    ann.send("/events", title="SECRETEVENT", date=day, repeat="none", private="on", countdown="on", remind="0")
    assert "SECRETGIFT" in everything(ann)
    seen = everything(bo)
    assert "SECRET" not in seen
    for url in ("/gifts/1/bought", "/gifts/1/edit", "/gifts/1/delete", "/events/1/edit",
                "/events/1/done", "/events/2/delete"):
        assert bo.send(url, title="x", date=day, repeat="none").status_code == 404, url


def test_wishlist_owner_never_sees_bought(clients):
    ann, bo = clients
    ann.send("/gifts", kind="wish", title="socks")
    before = ann.get("/gifts").text
    assert bo.send("/gifts/1/bought").status_code == 302
    assert ann.get("/gifts").text == before
    assert ann.send("/gifts/1/bought").status_code == 404
    assert "Bought" in bo.get("/gifts").text


def test_answers_and_votes_hidden_until_both(clients):
    ann, bo = clients
    ann.send("/question", text="ANNSANSWER")
    assert "ANNSANSWER" not in bo.get("/").text
    bo.send("/question", text="bo says")
    assert "ANNSANSWER" in bo.get("/").text
    ann.send("/items", kind="meal", title="tacos", notes="tortillas\nbeans")
    ann.send("/dinner/1/yes")
    assert "ann: yes" not in bo.get("/dinner").text
    bo.send("/dinner/1/yes")
    assert "Match!" in bo.get("/dinner").text
    bo.send("/dinner/1/shop")
    bo.send("/dinner/1/shop")
    assert row("SELECT count(*) FROM items WHERE kind='grocery'")[0] == 2


def test_lists_match_and_every_page_with_data(clients):
    ann, bo = clients
    ann.send("/items", kind="movie", title="Heat")
    ann.send("/items/1/want")
    assert "You both want this" not in ann.get("/lists/movie").text
    bo.send("/items/1/want")
    bo.send("/items/1/rate", rating="4")
    assert "You both want this" in ann.get("/lists/movie?pick=1").text
    ann.send("/house", category="Sizes", label="Shoes", value="9")
    ann.send("/events", title="Trip", date=logic.today().isoformat(), repeat="monthly", countdown="on", remind="1")
    ann.send("/ping", text="Heading home 🚗")
    assert "Heading home" in bo.get("/").text
    everything(bo)


def test_games_and_share_api(clients):
    ann, bo = clients
    ann.send("/games/3/result", raw="Wordle 1,650 3/6*")
    bo.send("/games/3/result", raw="Wordle 1,650 X/6")
    page = ann.get("/games").text
    assert "3/6" in page and "X/6" in page and "ann (1 wins)" in page

    token = row("SELECT token FROM users WHERE username='bo'")[0]
    auth = {"Authorization": f"Bearer {token}"}
    text = "www.maptap.gg June 3\n99🎯 95🏅 100🎯 95🏅 90👑\nFinal score: 949"
    r = bo.application.test_client().post("/api/share", json={"text": text}, headers=auth)
    assert r.json["message"] == "MapTap: saved 949."
    assert bo.post("/api/share", json={"text": text}).status_code == 401
    assert bo.post("/api/share", json={"text": "hello"}, headers=auth).status_code == 422
    assert bo.post("/api/share", json=[1], headers=auth).status_code == 400


def test_bad_input_and_csrf(clients):
    ann, _ = clients
    assert ann.post("/items", data={"kind": "todo", "title": "x"}).status_code == 400
    assert ann.send("/gifts", kind="gift", title="x", url="javascript:alert(1)").status_code == 400
    assert ann.send("/gifts", kind="gift", title="x", price="lots").status_code == 400
    assert ann.send("/events", title="x", date="nope", repeat="none").status_code == 400
    assert ann.get("/calendar?month=2026-13").status_code == 400
    assert ann.post("/push/subscribe", json={"endpoint": "http://127.0.0.1", "keys": {}},
                    headers={"X-CSRF": ann.csrf}).status_code == 400
    r = ann.send("/gifts", kind="gift", title="x", price="$20")
    assert "Back home" in r.text and "must be a number" in r.text
    assert ann.application.test_client().get("/nope").status_code in (302, 404)
    assert ann.application.test_client().get("/gifts").status_code == 302


def test_layout_saved_per_user(clients):
    ann, bo = clients
    r = ann.post("/layout", json={"order": ["games", "bogus"], "hidden": ["pings"]}, headers={"X-CSRF": ann.csrf})
    assert r.status_code == 204
    assert ann.get("/").text.index('data-id="games"') < ann.get("/").text.index('data-id="today"')
    assert bo.get("/").text.index('data-id="today"') < bo.get("/").text.index('data-id="games"')
