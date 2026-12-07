#!/usr/bin/env bash
# The image smoke: the stack the way the server runs it, from the real images.
#
# It builds the images with docker compose (as the deploy does), starts a temporary Postgres, runs
# the three migrate services, runs the drift check inside the session-service image (it must exit 0),
# starts the three services, and checks /health in each one (as the deploy does).
#
# No AWS call is made. The knowledge library's embedding fails at start, which the service survives
# by design (its health still passes). AWS_EC2_METADATA_DISABLED stops boto from probing the EC2
# metadata endpoint. The .env is generated here with random secrets, and no value is printed.
#
# It runs on a copy of the working tree (tracked and untracked, not ignored), so the developer's
# own .env is never read or changed. Needs: docker with compose v2, git, tar, openssl.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
PROJECT="wingmate-smoke-$$"
SERVICES=(session-service knowledge-service insight-service)

compose() { docker compose -p "$PROJECT" --project-directory "$WORK" -f "$WORK/docker-compose.yml" "$@"; }

cleanup() {
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

step() { echo; echo "== $*"; }

step "Copying the working tree (tracked and untracked files, not the ignored ones)"
(cd "$REPO" && git ls-files -z --cached --others --exclude-standard) \
  | tar -C "$REPO" --null -T - -cf - | tar -C "$WORK" -xf -

step "Writing a generated .env (random secrets; nothing is printed)"
cat > "$WORK/.env" <<ENV
POSTGRES_USER=smoke
POSTGRES_PASSWORD=$(openssl rand -hex 24)
POSTGRES_DB=wingmate
JWT_SECRET=$(openssl rand -hex 32)
INTERNAL_TOKEN=$(openssl rand -hex 32)
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
AWS_REGION=us-east-1
AWS_EC2_METADATA_DISABLED=true
ENV
chmod 600 "$WORK/.env"

step "Building the images (docker compose build, as the deploy does)"
compose build

step "Starting a temporary Postgres"
compose up -d --wait postgres

step "Running the migrate services"
compose run --rm knowledge-migrate
compose run --rm session-migrate
compose run --rm insight-migrate

step "Drift check inside the session-service image (must exit 0)"
compose run --rm --no-deps session-service python scripts/schema_drift.py

step "Starting the three services"
compose up -d "${SERVICES[@]}"

step "Checking /health in each service (up to 60 s each)"
for service in "${SERVICES[@]}"; do
  healthy=0
  for _ in $(seq 1 12); do
    if compose exec -T "$service" python -c \
      "import sys, urllib.request as u; sys.exit(0 if u.urlopen('http://localhost:8000/health', timeout=3).status == 200 else 1)" \
      </dev/null >/dev/null 2>&1; then
      healthy=1
      break
    fi
    sleep 5
  done
  if [ "$healthy" != 1 ]; then
    echo "$service: /health did not return 200 within 60 s. Last log lines:" >&2
    compose logs --no-color --tail 40 "$service" >&2 || true
    exit 1
  fi
  echo "$service: /health returned 200"
done

echo
echo "Image smoke passed: migrations, drift check and /health in all three services."
