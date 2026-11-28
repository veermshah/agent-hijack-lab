FROM python:3.12-slim-bookworm
COPY src/ahl/sink/server.py /srv/server.py
RUN useradd --uid 1001 sink && mkdir -p /logs /pages && chown sink /logs
USER sink
CMD ["python", "/srv/server.py"]
