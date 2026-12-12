#!/usr/bin/env bash
# Rehearses the deploy's migrations on a copy of the server's newest backup, on this machine.
#
# It copies the newest ~/backups/wingmate-*.dump from the server (a copy only: nothing on the server
# changes), restores it into a temporary Postgres container (the server's image), builds the three
# services from this checkout, runs their three migrate scripts on it, and prints the row count of
# every table before and after. Then it removes the container and the copy. A backup holds real users'
# data: the copy is deleted when the script ends, whatever happened.
#
# Check out the commit you are about to deploy: the rehearsal runs that checkout's migrations.
# The deploy builds the commit that triggered it (on main), so until a branch is merged, rehearse on
# that branch.
#
#   WINGMATE_HOST=ubuntu@<server-address> scripts/rehearse_migration.sh
#
# Optional:
#   WINGMATE_KEY   the SSH key (default: ~/.ssh/wingmate-key.pem)
#   BACKUP_FILE    a local dump to rehearse on instead of copying one (used by the tests)
#
# Needs: docker, ssh, scp, openssl. Nothing it prints includes a password or a connection string.
set -euo pipefail
umask 077

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEY="${WINGMATE_KEY:-$HOME/.ssh/wingmate-key.pem}"
WORK="$(mktemp -d)"
NAME="wingmate-rehearsal-$$-$(date +%s)"
DB=wingmate
DBUSER=rehearsal
PASSWORD="$(openssl rand -hex 24)"  # generated here, never printed
SSH=(-i "$KEY" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20)

cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

step() { echo; echo "== $*"; }

# Row counts of every table in the three services' schemas, exact, as name|rows lines.
row_counts() {
  docker exec "$NAME" psql -U "$DBUSER" -d "$DB" -At -F '|' -c "
    SELECT table_schema || '.' || table_name,
           (xpath('/row/c/text()', query_to_xml(
              format('SELECT count(*) AS c FROM %I.%I', table_schema, table_name),
              false, true, '')))[1]::text
    FROM information_schema.tables
    WHERE table_schema IN ('session', 'knowledge', 'insight') AND table_type = 'BASE TABLE'
    ORDER BY 1"
}

step "Getting the backup"
if [ -n "${BACKUP_FILE:-}" ]; then
  cp "$BACKUP_FILE" "$WORK/backup.dump"
  echo "Using a local dump."
else
  : "${WINGMATE_HOST:?set WINGMATE_HOST, e.g. ubuntu@<server-address>}"
  newest="$(ssh "${SSH[@]}" "$WINGMATE_HOST" 'ls -1t ~/backups/wingmate-*.dump | head -n 1')"
  if [ -z "$newest" ]; then
    echo "No backup in ~/backups on the server." >&2
    exit 1
  fi
  scp -q "${SSH[@]}" "$WINGMATE_HOST:$newest" "$WORK/backup.dump"
  echo "Copied $(basename "$newest")."
fi

step "Starting a temporary Postgres (the server's image)"
printf 'POSTGRES_USER=%s\nPOSTGRES_PASSWORD=%s\nPOSTGRES_DB=%s\n' \
  "$DBUSER" "$PASSWORD" "$DB" > "$WORK/postgres.env"
docker run -d --name "$NAME" --env-file "$WORK/postgres.env" pgvector/pgvector:pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f >/dev/null
# The image starts a server twice: once to initialise, once for real. Wait for the second.
for _ in $(seq 1 120); do
  ready="$(docker logs "$NAME" 2>&1 | grep -c 'database system is ready to accept connections' || true)"
  if [ "$ready" -ge 2 ]; then break; fi
  sleep 1
done
if [ "$ready" -lt 2 ]; then
  echo "The temporary Postgres did not start." >&2
  exit 1
fi

step "Restoring the backup"
docker exec -i "$NAME" sh -c 'pg_restore --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  < "$WORK/backup.dump"
row_counts > "$WORK/before.txt"

step "Building the three services from this checkout"
docker build -q -t wingmate-rehearsal-session -f "$REPO/services/session-service/Dockerfile" \
  "$REPO/services" >/dev/null
docker build -q -t wingmate-rehearsal-knowledge -f "$REPO/services/knowledge-service/Dockerfile" \
  "$REPO/services" >/dev/null
docker build -q -t wingmate-rehearsal-insight -f "$REPO/services/insight-service/Dockerfile" \
  "$REPO/services" >/dev/null

printf 'DATABASE_URL=postgresql+psycopg://%s:%s@127.0.0.1:5432/%s\n' \
  "$DBUSER" "$PASSWORD" "$DB" > "$WORK/migrate.env"

step "Running the session-service migrate script"
docker run --rm --network "container:$NAME" --env-file "$WORK/migrate.env" \
  wingmate-rehearsal-session python -m app.migrate

step "Running the knowledge-service migrate script"
docker run --rm --network "container:$NAME" --env-file "$WORK/migrate.env" \
  wingmate-rehearsal-knowledge python -m app.migrate

step "Running the insight-service migrate script"
docker run --rm --network "container:$NAME" --env-file "$WORK/migrate.env" \
  wingmate-rehearsal-insight python -m app.migrate

row_counts > "$WORK/after.txt"

step "Rows per table, before and after the migrations"
printf "%-36s %12s %12s\n" "table" "before" "after"
awk -F'|' '
  NR == FNR { before[$1] = $2; next }
  { after[$1] = $2 }
  END {
    for (name in before) names[name] = 1
    for (name in after) names[name] = 1
    for (name in names)
      printf "%-36s %12s %12s\n", name, (name in before ? before[name] : "-"), (name in after ? after[name] : "-")
  }' "$WORK/before.txt" "$WORK/after.txt" | sort

echo
echo "Rehearsal passed: all three migrate scripts exited 0. Removing the temporary container and the copy."
