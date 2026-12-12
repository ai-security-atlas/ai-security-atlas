#!/usr/bin/env bash
# Runs once when the codespace is created (and in prebuilds). Builds inside the codespace's own Docker daemon;
# never run this on a laptop: it would rebuild the local atlas-labs/workbench:v4 and atlas-labs/atlas-app:v3.
set -euo pipefail
[ "${CODESPACES:-}" = "true" ] || { echo "post-create.sh is for GitHub Codespaces only"; exit 1; }
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
cd "$(dirname "$0")/../labs"
[ -f .env ] || cp .env.example .env
# Builds under the default tags from .env (WORKBENCH_TAG=v4, ATLAS_APP_TAG=v3), so the README Observe text stays true.
docker compose --profile workbench --profile rag-agent build workbench atlas-app
echo "Labs ready. Default backend: Ollama in Docker (CPU). See labs/RUNNING-IN-THE-CLOUD.md#github-codespaces."
