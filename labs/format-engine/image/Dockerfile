FROM python:3.12.16-bookworm@sha256:1881c05f01b230414fa4b1fc23f0ac4890a34d1ebdfddbf8e06324dc0bf02ff3
COPY requirements.txt /tmp/requirements.txt
RUN g++ --version && nm --version && pip install --no-cache-dir --only-binary=:all: --require-hashes --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/requirements.txt
ENV HOME=/tmp PYTHONPATH=/shared PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 TORCHINDUCTOR_COMPILE_THREADS=1
WORKDIR /lab
USER 1000:1000
