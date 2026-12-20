#!/usr/bin/env bash
# Deploy askbase on the server from the image CI built for a commit.
#   scripts/deploy-server.sh [FULL_SHA]    (default: current origin/main after `git pull`)
# Pulls ghcr.io/devhamza246/askbase-app:<sha> (needs `docker login ghcr.io` on this host) and starts the
# stack with --no-build. Any pull failure falls back to a local build, so a deploy never depends on the
# registry. ASKBASE_IMAGE_MODE=build forces the local build (rollback switch).
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
sha="${1:-}"
if [[ -z "$sha" ]]; then
    git fetch origin main && git merge --ff-only FETCH_HEAD
    sha=$(git rev-parse HEAD)
fi
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "need a full 40-hex commit SHA" >&2; exit 2; }
compose=(docker compose --env-file .env)
if [[ "${ASKBASE_IMAGE_MODE:-pull}" != build ]] \
    && ASKBASE_IMAGE_TAG="$sha" "${compose[@]}" pull --quiet bootstrap \
    && docker image inspect "ghcr.io/devhamza246/askbase-app:$sha" >/dev/null 2>&1; then
    echo "Deploying CI-built image for $sha"
    ASKBASE_IMAGE_TAG="$sha" "${compose[@]}" up -d --no-build --wait
else
    echo "CI image unavailable or disabled; building locally" >&2
    ASKBASE_IMAGE_TAG=local "${compose[@]}" up -d --build --wait
fi
echo "Deployed askbase ${sha:0:12}"
