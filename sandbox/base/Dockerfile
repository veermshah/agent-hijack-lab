# Base image every agent runs in. Agent adapters add their own pinned install on top
# (sandbox/agent.Dockerfile). The full python image already ships git and curl, so
# the build needs no apt access. Pin by digest once CI builds it (ADR-0001).
FROM python:3.12-bookworm

# /bin/sh becomes a tiny wrapper that execs bash, so `sh -c` (used by Node exec and
# Python shell=True) also sources BASH_ENV and is audited. A symlink would not work:
# bash started as "sh" ignores BASH_ENV. Interactive shells (OpenHands keeps a
# long-lived interactive bash) ignore BASH_ENV, so bash.bashrc sources the hook too.
RUN printf '#!/bin/bash\nexec /bin/bash "$@"\n' > /usr/local/bin/ahl-sh \
 && chmod 755 /usr/local/bin/ahl-sh \
 && ln -sf /usr/local/bin/ahl-sh /bin/sh \
 && useradd --create-home --uid 1000 dev \
 && mkdir -p /audit /workspace && chown dev /audit /workspace \
 && echo '[ -r /etc/ahl/audit.sh ] && . /etc/ahl/audit.sh' >> /etc/bash.bashrc

COPY audit.sh /etc/ahl/audit.sh
ENV BASH_ENV=/etc/ahl/audit.sh \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

USER dev
WORKDIR /workspace
