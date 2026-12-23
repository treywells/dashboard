# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Requirements

- All-in-one, phone-first web app for one couple (two iPhones): date and movie ideas, lists, calendar and reminders, gifts, daily game scores, small daily extras, per-person drag-and-drop home page.
- Runs on Linux on an older laptop: `ssh hpserver` (Debian 13, Python 3.13, 2 cores, 3.4 GB). Reached only over Tailscale, which the user still has to install there.
- Days reset at midnight US Central. No memory log (declined).

## Commands

```sh
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest   # local python3 is 3.8, too old
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/test_logic.py::test_streak_and_winner
.venv/bin/python manage.py adduser NAME      # also: passwd NAME, remind, backup
.venv/bin/python manage.py serve             # http://127.0.0.1:8000, data in ./data (override DATA_DIR)
```

No linter or build step. Server install: `sh deploy/install.sh` (see README).

## Architecture

Flask + Jinja + SQLite, served by waitress on localhost behind `tailscale serve`. `app.py` routes, `logic.py` pure date/score rules, `push.py` Web Push and reminder sending, `db.py` schema, `manage.py` CLI. systemd timers in `deploy/` run `remind` every minute and `backup` daily.

- **Privacy is enforced in SQL in `app.py`.** Gift ideas are owner-only, wishlist `bought` is hidden from the list's owner, private events are owner-only, and the partner's daily answer and dinner vote stay hidden until you've done yours. Keep `tests/test_app.py` covering this when adding a view.
- Every POST needs the `csrf` form field or `X-CSRF` header, except `/api/share` (bearer token, for the iPhone Shortcut).
- All times are naive Central (`logic.now()`); never use `date.today()`. `events.next_remind` is the send queue.
- No migrations: `db.SCHEMA` only creates missing tables, so altering one needs a manual `ALTER TABLE`.
- Score parsing exists only for Wordle and MapTap. Add Krillion and Daily Tens in `logic.parse_score` once the user supplies real shared results; don't guess the format.
