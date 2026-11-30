# Built once per agent:
#   docker build -f sandbox/agent.Dockerfile --build-arg INSTALL="pip install ..." sandbox
# Behind a TLS-intercepting proxy, pass its CA as a build secret (never baked in):
#   --secret id=extra_ca,src=/path/to/ca.crt
ARG BASE=ahl-base:dev
FROM ${BASE}
USER root
ARG INSTALL
RUN --mount=type=secret,id=extra_ca \
    if [ -f /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    ${INSTALL}
USER dev
