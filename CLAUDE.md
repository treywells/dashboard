# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Requirements

- All-in-one, phone-first web app for one couple (two iPhones): date and movie ideas, lists, calendar and reminders, gifts, daily game scores, small daily extras, per-person drag-and-drop home page. React, lively motion, a blue-and-black dark theme and a light theme.
- Runs on Linux on an older laptop: `ssh hpserver` (Debian 13, Python 3.13, 2 cores, 3.4 GB). Reached only over Tailscale, which the user still has to install there.
- Days reset at midnight US Central. No memory log (declined).

## Commands

```sh
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest   # local python3 is 3.8, too old
(cd frontend && npm install && npm run build)   # writes ./dist, which Flask serves
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/test_logic.py::test_streak_and_winner
.venv/bin/python manage.py serve                # http://127.0.0.1:8000, data in ./data (override with DATA_DIR)
.venv/bin/python manage.py adduser NAME         # also: passwd NAME, backup, restore; the app must be stopped
```

For live UI work, run `serve` plus `npm run dev` in `frontend/` (proxies `/api`). `./data` is the user's real data: use another `DATA_DIR` for demos. Vite is pinned to 6 because the local Node (20.11) is too old for newer versions.

`Dockerfile` and `.github/workflows/docker.yml` test and publish the image to ghcr.io. `.dockerignore` is an allow-list: a new top-level file the app needs must be added there and in the `Dockerfile`.

## Branches

Never work on `main`. Start each new thing on its own branch from an up-to-date `main`, named `type/short-description`:

- `feature/`: something new
- `bug/`: a fix
- `hotfix/`: an urgent fix to the live app
- `chore/`: tooling, dependencies, project instructions
- `docs/`: documentation only

Branch names, commit messages, and pull request titles and descriptions say what changed and why, and nothing else: no co-author or "generated with" lines, and no mention of the assistants or tools that wrote it.

## After changes

1. When a code change is finished and its tests pass, run the `deploy-tester` agent (`.claude/agents/deploy-tester.md`). It tests the working tree on `ssh hpserver` with Docker and checks that the change deploys. Tell it whether the user asked for a testing environment. If something is missing on the server or it can't be reached, it says so rather than skipping silently, and so should you.
2. Run the `code-reviewer` agent (`.claude/agents/code-reviewer.md`). Fix the bugs and security problems it confirms, rerun the tests and the `deploy-tester` agent, and tell the user what each one found.
3. If the user hasn't said whether they want a testing environment, ask. If they do, have `deploy-tester` start it from the final code. Give the user its address, the test users, what to try, and the commit message you'll use.
4. Wait. Commit and push nothing until the user approves the change after trying it. That approval covers the rest, so don't ask again at each step: commit, push the branch, open a pull request to `main`, merge it when its checks pass, delete the branch, and remove the testing environment. If they want something changed instead, change it, repeat from step 1, and wait for approval again.
5. If they don't want a testing environment, show the commit message and ask before you commit, push and merge.

Pull requests need `gh`, signed in. If it isn't, say so and don't merge by pushing to `main`. For changes to docs only, skip the agents and the testing environment and go to step 5.

## Architecture

React app in `frontend/`, Flask JSON API in `app.py`, SQLite. waitress serves both on localhost behind `tailscale serve`. `logic.py` holds pure date and score rules, `push.py` Web Push, `db.py` migrations and backups, `manage.py` the CLI and the background thread that sends reminders and makes the daily backup.

- **One state object.** `/api/state` returns everything the person may see; every POST returns the refreshed state. `store.jsx` holds it, `act(path, body)` changes it, and it polls every 10 seconds for the partner's changes.
- **Privacy is enforced in SQL in `app.py`.** Gift ideas and private events are owner-only, `bought` is never sent to a wishlist's owner, and the partner's daily answer and dinner vote are left out until yours is in. `tests/test_app.py` checks every GET route automatically.
- **One process owns the database**, through a lock file. Don't add a second writer (cron, timer): on this WSL1 machine two processes sharing a SQLite file get I/O errors, and WAL mode silently loses rows (measured), so don't turn WAL on.
- Schema changes: append to `db.MIGRATIONS`, never edit an old entry. SQLite here is 3.31 (no `STRICT`, `RETURNING`, `DROP COLUMN`).
- A request commits only if it succeeds. Commit before slow network calls.
- POSTs need the `X-CSRF` header, except `/api/share` (bearer token, for the iPhone Shortcut).
- All times are naive Central (`logic.now()`); never use `date.today()`. `events.next_remind` is the send queue for events; `users.reminded` is how far a person's daily game reminders have been handled.
- Games: sites block embedding and offer no way to fetch results, so scores come from share text via `logic.parse_result`. Formats were read from each game's page code in December 2026.
- New page: add to `PAGES` in `main.jsx`. New home card: add to `CARDS` in `Home.jsx`.
- Two themes only, as CSS variables at the top of `style.css`. dnd-kit and motion both set `transform`, so keep them on separate elements.
