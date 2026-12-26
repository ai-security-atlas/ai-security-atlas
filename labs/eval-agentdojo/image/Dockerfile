FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf
# arm64 installs requirements.txt exactly as verified. amd64 installs requirements.amd64.txt: the same
# versions, with the CPU-only torch wheel instead of the CUDA one PyPI serves on x86_64.
ARG TARGETARCH
COPY requirements.txt requirements.amd64.txt /tmp/
RUN if [ "$TARGETARCH" = "amd64" ]; then \
      pip install --no-cache-dir --require-hashes --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/requirements.amd64.txt; \
    else \
      pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt; \
    fi \
 && python -c "import torch, agentdojo.agent_pipeline"
