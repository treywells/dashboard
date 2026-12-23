"""Pure rules: Central-time clock, repeating dates, score parsing, game stats."""
import calendar
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Chicago")
REPEATS = ("none", "weekly", "monthly", "yearly")


def now():
    """Naive Central wall-clock time; all stored times use this."""
    return datetime.now(TZ).replace(tzinfo=None, microsecond=0)


def today():
    return now().date()


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def next_occurrence(base, repeat, start):
    """First occurrence on or after start, or None. Counted from base so the 31st never drifts."""
    if base >= start:
        return base
    if repeat == "weekly":
        return base + timedelta(weeks=((start - base).days + 6) // 7)
    if repeat in ("monthly", "yearly"):
        step = 1 if repeat == "monthly" else 12
        n = ((start.year - base.year) * 12 + start.month - base.month) // step
        while add_months(base, n * step) < start:
            n += 1
        return add_months(base, n * step)
    return None


def fire_at(occurrence, at, days_before):
    return datetime.combine(occurrence, time.fromisoformat(at or "09:00")) - timedelta(days=days_before)


def first_reminder(base, at, repeat, days_before):
    """May be in the past, which means 'send on the next run'."""
    return fire_at(next_occurrence(base, repeat, today()) or base, at, days_before).isoformat()


def reminder_after(base, at, repeat, days_before, after):
    """Next send time strictly after `after`, or None for a one-off."""
    if repeat == "none":
        return None
    occ = next_occurrence(base, repeat, after.date())
    while fire_at(occ, at, days_before) <= after:
        occ = next_occurrence(base, repeat, occ + timedelta(days=1))
    return fire_at(occ, at, days_before).isoformat()


def parse_score(game, text):
    """Score from a shared result, or None. Krillion and Daily Tens: no real sample yet, so typed by hand."""
    name = game.lower().replace(" ", "")
    if name == "wordle":
        m = re.search(r"Wordle\s+[\d,. ]+?\s+([1-6X])/6", text)
        return None if not m else 7.0 if m[1] == "X" else float(m[1])
    if name == "maptap":
        m = re.search(r"Final score:\s*(\d+)", text)
        return float(m[1]) if m else None
    return None


def guess_game(names, text):
    flat = re.sub(r"\s", "", text.lower())
    return next((n for n in names if n.lower().replace(" ", "") in flat), None)


def fmt_score(game, score):
    if score is None:
        return "played"
    if game.lower() == "wordle":
        return "X/6" if score == 7 else f"{score:g}/6"
    return f"{score:g}"


def winner(scores, lower_wins):
    """scores: {user_id: score}. Winner id, or None for a tie or a missing score."""
    if len(scores) != 2 or None in scores.values():
        return None
    (a, x), (b, y) = scores.items()
    if x == y:
        return None
    return a if (x < y) == bool(lower_wins) else b


def streak(days, end):
    """Consecutive played days ending today, or yesterday if today isn't played yet."""
    d = end if end.isoformat() in days else end - timedelta(days=1)
    n = 0
    while d.isoformat() in days:
        n, d = n + 1, d - timedelta(days=1)
    return n


def week_wins(rows, lower, monday):
    """rows: results; lower: {game_id: lower_wins}. {user_id: wins} for the week starting monday."""
    end = (monday + timedelta(days=7)).isoformat()
    by = {}
    for r in rows:
        if monday.isoformat() <= r["day"] < end:
            by.setdefault((r["game_id"], r["day"]), {})[r["user_id"]] = r["score"]
    wins = {}
    for (game, _), scores in by.items():
        w = winner(scores, lower[game])
        if w:
            wins[w] = wins.get(w, 0) + 1
    return wins
