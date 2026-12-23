# dashboard

A private dashboard for two.

## Run locally

```sh
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd frontend && npm install && npm run build)
.venv/bin/python manage.py adduser NAME   # once for each of you
.venv/bin/python manage.py serve          # http://127.0.0.1:8000
```

The app must be stopped while you use the other `manage.py` commands.

## Install on hpserver

1. Build here (hpserver needs no Node), copy it over, then run the installer. It asks for sudo, and for both of your names and passwords the first time. Use the same commands to update later; your data stays.

   ```sh
   (cd frontend && npm install && npm run build)
   tar --exclude=./.venv --exclude=./data --exclude=./.git --exclude=./frontend/node_modules -cz . | ssh hpserver 'mkdir -p dashboard && tar xz -C dashboard'
   ssh -t hpserver 'sh dashboard/deploy/install.sh'
   ```

2. Install Tailscale, then turn on MagicDNS and HTTPS certificates in its admin console. Certificates put the machine and tailnet names in public logs.
3. `sudo tailscale serve --bg 8000` (not `funnel`, which is public).
4. Put the `https://hpserver.<tailnet>.ts.net` address in `APP_URL` in `/etc/dashboard.env`, then `sudo systemctl restart dashboard`.

Always use that address: sign-in needs HTTPS on the server.

Logs: `journalctl -u dashboard`.

## Run with Docker

Use this or `install.sh`, not both. Pushes to `main` and `v*` tags publish `ghcr.io/treywells/dashboard` (GitHub Actions, after the tests pass). If the package is private, first run `docker login ghcr.io` with a token that has `read:packages`.

```sh
docker run -it --rm -v dashboard:/data ghcr.io/treywells/dashboard python manage.py adduser NAME   # once for each of you
docker run -d --name dashboard --restart unless-stopped -p 127.0.0.1:8000:8000 -v dashboard:/data \
  -e SECURE_COOKIES=1 -e APP_URL=https://hpserver.<tailnet>.ts.net ghcr.io/treywells/dashboard
```

Then set up `tailscale serve` as above. Keep `127.0.0.1:` in `-p`, or the app is open to your whole network. Leave out `SECURE_COOKIES` to try it over plain http.

To update: `docker pull ghcr.io/treywells/dashboard`, then `docker rm -f dashboard` and run the second command again. Your data stays in the `dashboard` volume. For `passwd`, `backup` or `restore`, `docker stop dashboard` first, then run them like `adduser` above.

## Backups

The app checks and saves a backup every day in `data/backups/` (14 kept), and another before any database upgrade. They are on the same disk, so copy them elsewhere now and then. To go back to one, on the server:

```sh
cd ~/dashboard && sudo systemctl stop dashboard
.venv/bin/python manage.py restore              # lists the backups
.venv/bin/python manage.py restore 2026-12-23   # what you had is kept, in a folder it names
sudo systemctl start dashboard
```

## iPhone setup

On each phone:

1. Update to iOS 16.4 or newer.
2. Connect Tailscale.
3. Open the app's address in Safari.
4. Tap "Add to Home Screen".
5. Open the installed app, go to More → Settings and tap "Enable on this device".

## "Send to dashboard" Shortcut

In the Shortcuts app, make a new shortcut:

1. In its details, turn on **Show in Share Sheet** and accept **Text** and **URLs**.
2. Add **Get Contents of URL**. URL: in the app, More → Settings → "Show address and token". Method: **POST**.
3. Header `Authorization` = `Bearer YOUR_TOKEN` (token is in Settings).
4. Request body: **JSON**, one Text field `text` = **Shortcut Input**.
5. Add **Get Dictionary Value** `message`, then **Show Notification** with it.

Then in a game, tap Share and choose the shortcut.
