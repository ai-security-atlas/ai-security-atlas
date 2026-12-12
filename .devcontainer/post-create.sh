#!/usr/bin/env bash
# Runs once when the codespace is created (and in prebuilds). Builds inside the codespace's own Docker daemon;
# never run this on a laptop: it would rebuild the local atlas-labs/workbench:v4 and atlas-labs/atlas-app:v3.
set -euo pipefail
[ "${CODESPACES:-}" = "true" ] || { echo "post-create.sh is for GitHub Codespaces only"; exit 1; }
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
cd "$(dirname "$0")/../labs"
if [ ! -f .env ]; then
  cp .env.example .env
  # requirements.md: about half of the Docker CPUs; the .env.example default of 8 oversubscribes a 4-core codespace.
  n=$(( $(docker info --format '{{.NCPU}}' 2>/dev/null || nproc) / 2 )); [ "$n" -ge 1 ] || n=1
  sed -i "s/^OLLAMA_CPU_THREADS=[0-9]*/OLLAMA_CPU_THREADS=$n/" .env
fi
# Builds under the default tags from .env (WORKBENCH_TAG=v4, ATLAS_APP_TAG=v3), so the README Observe text stays true.
docker compose --profile workbench --profile rag-agent build workbench atlas-app
echo "Labs ready. Default backend: Ollama in Docker (CPU). See labs/RUNNING-IN-THE-CLOUD.md#github-codespaces."
