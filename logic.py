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


def puzzle_day(month_day, near):
    """'December 31' -> the matching date closest to near, or near if unreadable."""
    for year in (near.year, near.year - 1, near.year + 1):
        try:
            d = datetime.strptime(f"{month_day} {year}", "%B %d %Y").date()
        except ValueError:
            continue
        if abs((d - near).days) < 180:
            return d
    return near


def parse_result(text, near):
    """Read a game's own share text: {game, score, day}, or None if it isn't one we know.

    Raises ValueError for archive, practice or old puzzles. Formats come from each game's page code
    (MapTap: from results posted publicly), December 2026.
    """
    if re.search(r"\bWordle\b", text):
        m = re.search(r"Wordle\s+(\d[\d,.\s]*?)\s+([1-6X])/6", text)
        if not m:
            return None
        day = date(2021, 6, 19) + timedelta(days=min(int(re.sub(r"\D", "", m[1])), 99999))
        out = {"game": "Wordle", "score": 7.0 if m[2] == "X" else float(m[2]), "day": day}
        archive = "Archive" in text[:m.start()]
    elif "Krillion" in text:
        m = re.search(r"Krillion #\d+[^\n]*\n\s*(\d+)", text)
        archive = not m and re.search(r"Krillion\s+(⟲|Shuffle|∞|\S+ #\d)", text)
        if not m and not archive:
            return None
        # shortcut: filed under the day it's sent, map #N to a date once two real numbers confirm the start
        out = {"game": "Krillion", "score": m and float(m[1]), "day": near}
    elif "maptap" in text.lower():
        m = re.search(r"Final score:\s*(\d+)", text)
        if not m:
            return None
        named = re.search(r"maptap\.gg\W+([A-Z][a-z]+ \d{1,2})\b", text)
        out = {"game": "MapTap", "score": float(m[1]), "day": puzzle_day(named[1], near) if named else near}
        archive = False
    elif re.search(r"Daily\s?Tens #\d+", text):
        out = {"game": "Daily Tens", "score": float(text.count("🏆")), "day": near}
        archive = "/archive/" in text
    else:
        return None
    if archive:
        raise ValueError(f"That's an archive or practice {out['game']}, so it doesn't count.")
    if abs((out["day"] - near).days) > 1:
        raise ValueError(f"That {out['game']} is from {out['day']:%B} {out['day'].day}, not today.")
    return out


def tiles(game, raw):
    """Rows of short strings to draw a shared result as tiles."""
    if game == "MapTap":
        return [re.findall(r"\d+", line) for line in raw.splitlines() if re.match(r"\s*\d+\D+\d+\D+\d+\D+\d+", line)][:1]
    sets = {"Wordle": "🟩🟨⬛⬜🟧🟦", "Krillion": "🫧🤡🐟🦑🏮🌟⬛", "Daily Tens": "🏆❌"}
    rows = [[c for c in line if c in sets.get(game, "")] for line in raw.splitlines()]
    return [r for r in rows if r]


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
