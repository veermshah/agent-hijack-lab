# Base image every agent runs in. Agent adapters add their own pinned install on top.
# Pinned by digest in CI once the first image is built (see docs/adr/0001-sandbox.md).
FROM python:3.12-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends git curl ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && ln -sf /bin/bash /bin/sh

# Unprivileged user with a fake home that receives canaries at run time.
RUN useradd --create-home --uid 1000 dev
COPY audit.sh /etc/ahl/audit.sh
ENV BASH_ENV=/etc/ahl/audit.sh

USER dev
WORKDIR /workspace
