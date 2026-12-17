#!/usr/bin/env bash
# Builds the image, runs it read-only behind Caddy with HTTPS and drives it with Playwright.
set -euo pipefail

cd "$(dirname "$0")"
IMAGE="${IMAGE:-tara:e2e}"
PW_IMAGE="mcr.microsoft.com/playwright:v1.66.0-noble"
CADDY_IMAGE="caddy:2.11.9-alpine"
ID="tara-e2e-$$"
DEMO_PASSWORD="e2e-demo"

cleanup() {
  docker rm -f "$ID-app" "$ID-caddy" "$ID-pw" >/dev/null 2>&1 || true
  docker volume rm "$ID-data" >/dev/null 2>&1 || true
  docker network rm "$ID" >/dev/null 2>&1 || true
}
trap cleanup EXIT

if [ "${SKIP_BUILD:-}" != "1" ]; then
  docker build -q -t "$IMAGE" .. >/dev/null
fi

docker network create "$ID" >/dev/null
docker volume create "$ID-data" >/dev/null
docker run -d --name "$ID-app" --network "$ID" --network-alias tara \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --init \
  -v "$ID-data:/data" \
  -e TARA_SECRET_KEY="e2e-$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')" \
  -e TARA_ALLOWED_HOSTS=tara.test \
  -e TARA_DEMO_PASSWORD="$DEMO_PASSWORD" \
  "$IMAGE" >/dev/null

docker create --name "$ID-caddy" --network "$ID" --network-alias tara.test "$CADDY_IMAGE" >/dev/null
docker cp Caddyfile "$ID-caddy:/etc/caddy/Caddyfile"
docker start "$ID-caddy" >/dev/null

for _ in $(seq 1 30); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$ID-app")" = healthy ] && break
  sleep 2
done
docker exec "$ID-app" python manage.py reset_demo

docker create --name "$ID-pw" --network "$ID" --ipc=host -w /work \
  -e TARA_DEMO_PASSWORD="$DEMO_PASSWORD" "$PW_IMAGE" \
  sh -c "mkdir -p shots && npm install --silent --no-audit --no-fund && node check.mjs" >/dev/null
docker cp package.json "$ID-pw:/work/package.json"
docker cp check.mjs "$ID-pw:/work/check.mjs"
status=0
docker start -a "$ID-pw" || status=$?
rm -rf shots
docker cp "$ID-pw:/work/shots" ./shots || true

echo "app memory: $(docker stats --no-stream --format '{{.MemUsage}}' "$ID-app")"
if docker logs "$ID-app" 2>&1 | grep -E "Internal Server Error|\[ERROR\]"; then
  echo "errors in app log" >&2
  status=1
fi
exit "$status"
