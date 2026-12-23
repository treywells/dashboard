#!/bin/sh
# Run on the server, from the project folder, as your normal user: sh deploy/install.sh
set -eu
[ "$(id -u)" != 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
cd "$(dirname "$0")/.."
dir=$(pwd)
python3 -c 'import ensurepip' 2>/dev/null || sudo apt-get install -y python3-venv
python3 -m venv --clear .venv
.venv/bin/pip install -q -r requirements.txt
[ -f /etc/dashboard.env ] || printf '# Set to your Tailscale address, then restart.\nAPP_URL=https://hpserver.example.ts.net\nSECURE_COOKIES=1\nPORT=8000\n' | sudo tee /etc/dashboard.env >/dev/null
for unit in deploy/*.service deploy/*.timer; do
  sed "s|@USER@|$(id -un)|g; s|@DIR@|$dir|g" "$unit" | sudo tee "/etc/systemd/system/$(basename "$unit")" >/dev/null
done
sudo systemctl daemon-reload
sudo systemctl enable --now dashboard.service dashboard-remind.timer dashboard-backup.timer
sudo systemctl restart dashboard.service
echo "Installed. Add the two accounts: .venv/bin/python manage.py adduser NAME"
