# dashboard

A private dashboard for two.

## Run locally

```sh
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py adduser NAME   # once for each of you
.venv/bin/python manage.py serve          # http://127.0.0.1:8000
```

## Install on hpserver

1. Copy the code over, then run the installer (asks for sudo):

   ```sh
   tar --exclude=./.venv --exclude=./data --exclude=./.git -cz . | ssh hpserver 'mkdir -p dashboard && tar xz -C dashboard'
   ssh -t hpserver 'sh dashboard/deploy/install.sh'
   ```

2. Add both accounts: `.venv/bin/python manage.py adduser NAME`.
3. Install Tailscale, then turn on MagicDNS and HTTPS certificates in its admin console. Certificates put the machine and tailnet names in public logs.
4. `sudo tailscale serve --bg 8000` (not `funnel`, which is public).
5. Put the `https://hpserver.<tailnet>.ts.net` address in `APP_URL` in `/etc/dashboard.env`, then `sudo systemctl restart dashboard`.

Always use that address: sign-in needs HTTPS on the server.

Backups are written daily to `data/backups/` (14 kept). They are on the same disk, so copy them elsewhere now and then. To restore, stop the service and copy `dashboard.db`, `vapid.pem` and `secret` back into `data/`.

Logs: `journalctl -u dashboard -u dashboard-remind`.

## iPhone setup

On each phone:

1. Update to iOS 16.4 or newer.
2. Connect Tailscale.
3. Open the app's address in Safari.
4. Tap "Add to Home Screen".
5. Open the installed app, go to Settings and tap "Enable notifications".

## "Send to dashboard" Shortcut

In the Shortcuts app, make a new shortcut:

1. In its details, turn on **Show in Share Sheet** and accept **Text** and **URLs**.
2. Add **Get Contents of URL**. URL: the one shown in the app's Settings. Method: **POST**.
3. Header `Authorization` = `Bearer YOUR_TOKEN` (token is in Settings).
4. Request body: **JSON**, one Text field `text` = **Shortcut Input**.
5. Add **Get Dictionary Value** `message`, then **Show Notification** with it.

Then in a game, tap Share and choose the shortcut.
