#!/bin/sh
# Builds the image, adds an account, starts the app and signs in. Uses and removes only its own container, volume and image.
set -eu
cd "$(dirname "$0")/.."
docker() { command docker "$@"; }
if ! docker info >/dev/null 2>&1; then  # WSL1: the engine is Docker Desktop's, on the Windows side
  docker() { "/mnt/c/Program Files/Docker/Docker/resources/bin/docker.exe" "$@"; }
  docker info >/dev/null 2>&1 || { echo "Docker isn't running. Start Docker Desktop."; exit 1; }
fi
t=dashboard-test-$$
cleanup() { set +e; { docker rm -f $t; docker volume rm $t; docker rmi $t; } >/dev/null 2>&1; }
trap cleanup EXIT
trap 'cleanup; trap - EXIT; exit 130' INT TERM HUP
# only what the image needs, so ./data is never sent
tar c --exclude=node_modules Dockerfile .dockerignore requirements.txt ./*.py frontend | DOCKER_BUILDKIT=1 WSLENV=DOCKER_BUILDKIT docker build -t $t -
docker run --rm -v $t:/data -e NEW_PASSWORD=password1 $t python manage.py adduser ann
docker run -d --name $t -p 127.0.0.1::8000 -v $t:/data $t >/dev/null
url=http://127.0.0.1:$(docker port $t 8000 | tr -d '\r' | sed 's/.*://')
python3 - "$url" <<'PY' || { docker logs $t; exit 1; }
import json, sys, time, urllib.error, urllib.request as u
from http.cookiejar import CookieJar
web = u.build_opener(u.HTTPCookieProcessor(CookieJar()))
for tries in range(30):
    try:
        page = web.open(sys.argv[1], timeout=5).read()
        break
    except OSError:
        time.sleep(1)
else:
    sys.exit("The app didn't answer.")
assert b'id="root"' in page, "The built page is missing."
csrf = ""
try:
    csrf = json.load(web.open(sys.argv[1] + "/api/state", timeout=5))["csrf"]
except urllib.error.HTTPError as e:
    csrf = json.load(e)["csrf"]
r = u.Request(sys.argv[1] + "/api/login", json.dumps({"username": "ann", "password": "password1"}).encode(),
              {"Content-Type": "application/json", "X-CSRF": csrf})
assert json.load(web.open(r, timeout=20))["me"]["name"] == "ann"
PY
docker stop $t >/dev/null
code=$(docker inspect -f '{{.State.ExitCode}}' $t | tr -d '\r')
[ "$code" = 0 ] || { echo "Stopped with exit code $code instead of 0."; exit 1; }
echo "Docker: built, ran, signed in, stopped cleanly."
