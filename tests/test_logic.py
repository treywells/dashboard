from datetime import date, datetime, timezone

import pytest
from pywebpush import WebPushException

import db
import logic
import manage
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


def test_reminders_once_catch_up_retry_and_prune(clients, monkeypatch):
    ann, _ = clients
    ann.send("/events", title="bins", date="2020-01-06", repeat="weekly", remind="0")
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


def test_backup_and_two_user_limit(clients):
    push.key_path()
    con = db.connect()
    manage.backup(con)
    dest = db.DATA / "backups" / logic.today().isoformat()
    assert (dest / "dashboard.db").exists() and (dest / "vapid.pem").exists()
    with pytest.raises(SystemExit):
        manage.add_user(con, "cat", "x")
    con.close()
    assert push.public_key()
