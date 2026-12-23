#!/bin/sh
# Installs or updates. Run on the server as your normal user: sh deploy/install.sh
set -eu
[ "$(id -u)" != 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
cd "$(dirname "$0")/.."
dir=$(pwd)
[ -f dist/index.html ] || { echo "The app isn't built. On your computer: cd frontend && npm install && npm run build, then copy again."; exit 1; }
python3 -c 'import ensurepip' 2>/dev/null || sudo apt-get install -y python3-venv
sudo systemctl stop dashboard.service 2>/dev/null || true
python3 -m venv --clear .venv
.venv/bin/pip install -q -r requirements.txt
accounts() { .venv/bin/python -c 'import db; db.init(); print(db.connect().execute("SELECT count(*) FROM users").fetchone()[0])'; }
count=$(accounts)  # stops the install if the database can't be opened
while [ "$count" -lt 2 ]; do
  printf 'Name for the next account: '; read -r name
  [ -n "$name" ] || continue
  .venv/bin/python manage.py adduser "$name" || echo "Try again."
  count=$(accounts)
done
[ -f /etc/dashboard.env ] || printf '# Set to your Tailscale address, then restart.\nAPP_URL=https://hpserver.example.ts.net\nSECURE_COOKIES=1\nPORT=8000\n' | sudo tee /etc/dashboard.env >/dev/null
sed "s|@USER@|$(id -un)|g; s|@DIR@|$dir|g" deploy/dashboard.service | sudo tee /etc/systemd/system/dashboard.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now dashboard.service
echo "Installed and running."
