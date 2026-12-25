from datetime import date, datetime, time, timedelta, timezone

import pytest
from py_vapid import Vapid01
from pywebpush import WebPushException

import db
import logic
import push


@pytest.mark.parametrize("base,repeat,start,want", [
    (date(2026, 1, 31), "monthly", date(2026, 2, 1), date(2026, 2, 28)),
    (date(2026, 1, 31), "monthly", date(2026, 3, 1), date(2026, 3, 31)),
    (date(2024, 2, 29), "yearly", date(2025, 1, 1), date(2025, 2, 28)),
    (date(2026, 12, 1), "weekly", date(2026, 12, 9), date(2026, 12, 15)),
    (date(2026, 1, 1), "none", date(2026, 1, 2), None),
])
def test_next_occurrence(base, repeat, start, want):
    assert logic.next_occurrence(base, repeat, start) == want


@pytest.mark.parametrize("utc,day", [
    ((2026, 12, 24, 5, 59), date(2026, 12, 23)), ((2026, 12, 24, 6, 0), date(2026, 12, 24)),
    ((2027, 3, 15, 4, 59), date(2027, 3, 14)), ((2027, 3, 15, 5, 0), date(2027, 3, 15)),  # daylight time
])
def test_day_resets_at_central_midnight(utc, day):
    assert datetime(*utc, tzinfo=timezone.utc).astimezone(logic.TZ).date() == day


def test_streak_and_winner():
    days = {"2026-12-21", "2026-12-22"}
    assert logic.streak(days, date(2026, 12, 23)) == 2
    assert logic.streak(days, date(2026, 12, 24)) == 0
    assert logic.winner({1: 3, 2: 4}, True) == 1
    assert logic.winner({1: 3, 2: 4}, False) == 2
    assert logic.winner({1: 3, 2: None}, False) is None


T = date(2026, 12, 23)
DT_ROWS = "\n".join("       🏆   " + x for x in "🏆🏆❌❌❌")


@pytest.mark.parametrize("text,want", [
    ("Wordle 2,013 4/6\n\n⬛🟨⬛⬛⬛", ("Wordle", 4, T)),
    ("Wordle 2.013 X/6*", ("Wordle", 7, T)),
    ("Wordle 2,012 4/6", ("Wordle", 4, date(2026, 12, 22))),
    ("Krillion #161 🦐\n435\n\n🫧🐟🦑🏮🌟⬛🤡\n\nhttps://krillion.io", ("Krillion", 435, T)),
    ("www.maptap.gg December 23\n99🎯 95🏅 100🎯 95🏅 90👑\nFinal score: 949", ("MapTap", 949, T)),
    (f"DailyTens #400\n\n{DT_ROWS}\n\nhttps://dailytens.com/?ref=1", ("Daily Tens", 7, T)),
    ("lunch at 5/6?", None), ("I love Wordle", None),
])
def test_parse_result(text, want):
    got = logic.parse_result(text, T)
    assert (got and (got["game"], got["score"], got["day"])) == want


@pytest.mark.parametrize("text", [
    "Archive December 1, 2026\nWordle 1,991 4/6", "Wordle 1,991 4/6", "Krillion ⟲ #12 🦐\n435", "Krillion Shuffle ∞ 🦐\n435",
    "Krillion ∞ #4 🦐\n435", "www.maptap.gg June 3\n9🎯 9🎯 9🎯 9🎯 9🎯\nFinal score: 949",
    "DailyTens #3\n\n🏆 🏆\n\nhttps://dailytens.com/archive/2026-01-01",
])
def test_old_and_practice_results_refused(text):
    with pytest.raises(ValueError):
        logic.parse_result(text, T)


def test_new_year_results():
    assert logic.parse_result("maptap.gg December 31\nFinal score: 5", date(2027, 1, 1))["day"] == date(2026, 12, 31)


@pytest.mark.parametrize("url", ["https://x.ts.net", "https://x.ts.net:8443", "https://x.ts.net/", ""])
def test_push_contact_is_accepted(monkeypatch, url):
    monkeypatch.setenv("APP_URL", url)
    assert Vapid01.from_file(push.key_path()).sign({"sub": push.contact(), "aud": "https://push.example"})


def test_unplayed_games_reminder(clients, monkeypatch):
    ann, _ = clients
    sent, works = [], [True]
    monkeypatch.setattr(push, "send", lambda con, *args: sent.append(args) or works[0])
    ann.send("/reminder", at="00:00")
    con = db.connect()
    push.send_games(con)
    assert sent == []  # already past when it was picked: starts tomorrow
    ann.send("/reminder", at="19:00")
    ann.send("/games/1/notify", at="12:00", partner=True)
    ann.send("/games/2/notify", at="", partner=True)
    day = logic.today() + timedelta(days=1)
    con.execute("INSERT INTO results VALUES(3,1,?,4,'')", (day.isoformat(),))
    con.execute("INSERT INTO results VALUES(4,2,?,7,'')", (day.isoformat(),))
    con.commit()

    def check(hour, minute=0, on=day):
        sent.clear()
        push.send_games(con, datetime.combine(on, time(hour, minute)))
        return list(sent)

    assert check(11, 59) == []
    assert check(12) == [(1, "Games left today", "Krillion", "/games")]  # its own time
    assert check(12, 1) == []
    works[0] = False
    evening = [(1, "Games left today", "Daily Tens (bo played)", "/games")]  # not MapTap (never) or Wordle (played)
    assert check(19) == evening
    with monkeypatch.context() as m:
        m.setattr(logic, "now", lambda: datetime.combine(day, time(19, 0, 30)))
        ann.send("/games/3/notify", at=None, partner=False)  # no time changed: still tried again
    works[0] = True
    assert check(19, 1) == evening  # tried again
    assert check(19, 2) == []
    day += timedelta(days=1)
    assert check(23, on=day) == [(1, "Games left today", "Krillion, Wordle, Daily Tens", "/games")]

    day += timedelta(days=1)
    with monkeypatch.context() as m:
        m.setattr(logic, "now", lambda: datetime.combine(day, time(19, 1, 5)))
        # a passed time picked while the evening message is on its way
        m.setattr(push, "send", lambda con, *args: ann.send("/games/2/notify", at="19:01", partner=True))
        check(19, on=day)
    assert check(19, 2, on=day) == []
    con.close()


def test_reminders_once_catch_up_retry_and_prune(clients, monkeypatch):
    ann, _ = clients
    ann.send("/events", title="bins", date="2020-01-06", repeat="weekly", remind=0)
    con = db.connect()
    con.execute("UPDATE events SET next_remind='2020-01-06T09:00:00'")
    con.execute("INSERT INTO subs VALUES('https://x/1',1,'{}')")
    con.commit()
    sent, error = [], [OSError("offline")]

    def fake(*a, **kw):
        if error:
            raise error[0]
        sent.append(a)

    monkeypatch.setattr(push, "webpush", fake)
    monkeypatch.setattr(push, "key_path", lambda: "unused")
    con.execute("INSERT INTO subs VALUES('https://x/2',2,'{}')")
    con.commit()
    when = datetime(2026, 12, 23, 12, 0)
    push.send_due(con, when)  # offline: keeps it due
    assert con.execute("SELECT next_remind FROM events").fetchone()[0] == "2020-01-06T09:00:00"
    con.execute("DELETE FROM subs WHERE user_id=2")  # partner without a device is not a success
    push.send_due(con, when)
    assert con.execute("SELECT next_remind FROM events").fetchone()[0] == "2020-01-06T09:00:00"
    con.execute("INSERT INTO subs VALUES('https://x/2',2,'{}')")
    con.commit()
    error.clear()
    push.send_due(con, when)  # years late: once each, then next Monday
    push.send_due(con, when)
    assert len(sent) == 2
    assert con.execute("SELECT next_remind FROM events").fetchone()[0] == "2026-12-28T09:00:00"

    class Gone:
        status_code = 410

    error.append(WebPushException("gone", response=Gone()))
    push.send(con, 1, "t", "b")
    assert con.execute("SELECT count(*) FROM subs").fetchone()[0] == 1
    con.close()
