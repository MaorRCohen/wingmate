#!/usr/bin/env bash
# Builds wingmate_common (services/shared) once, as a wheel, into services/shared/dist/.
#
# The build runs on a copy of the source, without build isolation, with the build tool installed from
# services/shared/pylock.toml: exact version, sha256 checked, binary wheels only. So nothing is fetched
# unverified, and the source tree stays clean. Every service installs this one wheel. The Dockerfiles
# build the same wheel in their builder stage with the same commands.
#
#   scripts/build_shared.sh
#
# uv must be exactly UV_VERSION (the same pin as scripts/lock_deps.sh).
set -euo pipefail

UV_VERSION=0.13.6
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed. Install exactly uv $UV_VERSION (pip install --only-binary :all: uv==$UV_VERSION)." >&2
  exit 1
fi
HAVE="$(uv --version | awk '{print $2}')"
if [ "$HAVE" != "$UV_VERSION" ]; then
  echo "uv is $HAVE; this repo builds with uv $UV_VERSION. Install that one." >&2
  exit 1
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

uv venv --quiet --python 3.12 "$WORK/build"
uv pip install --quiet --python "$WORK/build/bin/python" --require-hashes --only-binary :all: \
  -r "$REPO/services/shared/pylock.toml"

cp -R "$REPO/services/shared" "$WORK/src"
rm -rf "$REPO/services/shared/dist"
uv build --quiet --wheel --no-build-isolation --python "$WORK/build/bin/python" \
  --out-dir "$REPO/services/shared/dist" "$WORK/src"

ls "$REPO/services/shared/dist"
