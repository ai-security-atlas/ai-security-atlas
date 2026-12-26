#!/usr/bin/env bash
# Build the lab images for linux/amd64 and linux/arm64 and push them to Docker Hub, one at a time.
#
#   _tools/publish_images.sh [--dry-run] [NAME ...]      (from labs/; default: every image below)
#
# Needs `docker login` for the target namespace and a buildx builder that can run both platforms
# (ATLAS_BUILDER, default atlas-multiarch; create one with
#  `docker buildx create --name atlas-multiarch --driver docker-container --platform linux/arm64,linux/amd64`).
# On an Apple Silicon Mac the amd64 half runs emulated and takes much longer than the arm64 half.
#
# Tags are new versions only. This script never builds, tags or pushes the local reference names
# atlas-labs/workbench:v4 or atlas-labs/atlas-app:v3. A tag that already exists on the registry is
# skipped unless ATLAS_REPUSH=1, so a published tag is not silently replaced.
set -euo pipefail

cd "$(dirname "$0")/.."
REGISTRY="${ATLAS_REGISTRY:-docker.io/alevsk}"
BUILDER="${ATLAS_BUILDER:-atlas-multiarch}"
PLATFORMS="${ATLAS_PLATFORMS:-linux/amd64,linux/arm64}"

# name  tag  context
IMAGES="
atlas-workbench       v5  workbench
atlas-app             v4  _shared/atlas_app
atlas-eval-agentdojo  v2  eval-agentdojo/image
atlas-format-engine   v2  format-engine/image
atlas-system-browser  v2  system-browser/image
"

DRY=0
[ "${1:-}" = "--dry-run" ] && { DRY=1; shift; }
WANT=" $* "

echo "$IMAGES" | while read -r name tag ctx; do
  [ -z "$name" ] && continue
  [ "$WANT" != "  " ] && [[ "$WANT" != *" $name "* ]] && continue
  ref="$REGISTRY/$name:$tag"
  if [ "${ATLAS_REPUSH:-0}" != 1 ] && docker buildx imagetools inspect "$ref" >/dev/null 2>&1; then
    echo "== $ref already published (ATLAS_REPUSH=1 replaces it)"; continue
  fi
  echo "== $ref  <-  labs/$ctx  ($PLATFORMS)"
  [ "$DRY" = 1 ] && continue
  start=$(date +%s)
  docker buildx build --builder "$BUILDER" --platform "$PLATFORMS" \
    --provenance=mode=min --sbom=true \
    --label "org.opencontainers.image.source=https://github.com/ai-security-atlas/ai-security-atlas" \
    --label "org.opencontainers.image.revision=$(git rev-parse --short HEAD)" \
    -t "$ref" --push "$ctx"
  echo "== $ref pushed in $(( $(date +%s) - start )) s"
  docker buildx imagetools inspect "$ref" | grep -E '^(Name|Digest)|Platform: +linux/(amd64|arm64)$'
done
