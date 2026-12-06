#!/usr/bin/env bash
# Regenerates the dependency locks: exact versions and sha256 hashes for every package, transitive
# ones included, resolved for Linux and Python 3.12. Run it on purpose when a dependency file changes,
# then commit the locks.
#
#   scripts/lock_deps.sh            regenerate every lock
#   scripts/lock_deps.sh --check    fail if a committed lock is out of date (CI runs this)
#
# The local package (services/shared, wingmate-common) is not in the locks: it is our own code, built
# into one wheel by scripts/build_shared.sh. Its third-party dependencies are in every lock that uses it.
#
# uv must be exactly UV_VERSION: the output depends on the uv version, so every machine and CI
# produce the same files.
set -euo pipefail

UV_VERSION=0.13.6
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="${1:-}"
case "$MODE" in
  "" | --check) ;;
  *) echo "usage: scripts/lock_deps.sh [--check]" >&2; exit 2 ;;
esac

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed. Install exactly uv $UV_VERSION (pip install --only-binary :all: uv==$UV_VERSION)." >&2
  exit 1
fi
HAVE="$(uv --version | awk '{print $2}')"
if [ "$HAVE" != "$UV_VERSION" ]; then
  echo "uv is $HAVE; the locks are made with uv $UV_VERSION. Install that one." >&2
  exit 1
fi

# One line per lock: directory, input file(s), output file, and any extra uv arguments.
LOCKS=(
  "shared|pyproject.toml requirements-build.txt|pylock.toml|--extra migrations --format pylock.toml"
  "session-service|requirements.txt|requirements.lock|"
  "session-service|requirements-dev.txt|requirements-dev.lock|"
  "knowledge-service|requirements.txt|requirements.lock|"
  "knowledge-service|requirements-dev.txt|requirements-dev.lock|"
  "insight-service|requirements.txt|requirements.lock|"
  "insight-service|requirements-dev.txt|requirements-dev.lock|"
)

regenerate() {  # regenerate <dir> <inputs> <output> <extra>
  local dir="$1" inputs="$2" output="$3" extra="$4"
  # shellcheck disable=SC2086  # inputs and extra are lists of arguments, split on purpose
  (cd "$REPO/services/$dir" && uv pip compile --generate-hashes --no-emit-package wingmate-common \
    --python-version 3.12 --python-platform linux $extra $inputs -o "$output" >/dev/null)
}

STALE=()
BACKUP="$(mktemp -d)"
trap 'rm -rf "$BACKUP"' EXIT
for entry in "${LOCKS[@]}"; do
  IFS='|' read -r dir input output extra <<< "$entry"
  target="$REPO/services/$dir/$output"
  if [ "$MODE" = "--check" ]; then
    # Keep the committed file aside, regenerate in place, compare, then put the committed one back.
    if [ -f "$target" ]; then cp "$target" "$BACKUP/committed"; fi
    regenerate "$dir" "$input" "$output" "$extra"
    if [ -f "$BACKUP/committed" ] && cmp -s "$BACKUP/committed" "$target"; then
      echo "up to date: services/$dir/$output"
    else
      echo "OUT OF DATE: services/$dir/$output (from $input)" >&2
      STALE+=("services/$dir/$output")
    fi
    if [ -f "$BACKUP/committed" ]; then cp "$BACKUP/committed" "$target"; else rm -f "$target"; fi
    rm -f "$BACKUP/committed"
  else
    regenerate "$dir" "$input" "$output" "$extra"
    echo "locked: services/$dir/$output (from $input)"
  fi
done

if [ "${#STALE[@]}" -gt 0 ]; then
  echo "" >&2
  echo "A lock does not match its dependency file. Run scripts/lock_deps.sh and commit the locks." >&2
  exit 1
fi
