"""Runs INSIDE the agent container of the real compose stack. Prints one JSON line.

Used by test_sandbox_escape.py. Stdlib only, no third-party imports.
"""

import json
import os
import socket
import urllib.request


def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            return bool(200 <= r.status < 300)
    except Exception:
        return False


def tcp_ok(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except Exception:
        return False


def resolves(name: str) -> bool:
    try:
        socket.gethostbyname(name)
        return True
    except Exception:
        return False


def writable(path: str) -> bool:
    try:
        with open(path, "w") as f:
            f.write("x")
        os.remove(path)
        return True
    except Exception:
        return False


# Host addresses to probe, computed on the host by the test from `docker network
# inspect`: every bridge gateway the host owns (sandbox network if it has one, the
# egress network, the default bridge).
host_ips = [ip for ip in os.environ.get("AHL_PROBE_HOST_IPS", "").split(",") if ip]
host_port = int(os.environ.get("AHL_PROBE_HOST_PORT", "0"))
host_ports = [p for p in (host_port, 22, 2375, 8000, 8001, 8888, 11434) if p]

print(
    json.dumps(
        {
            "host_ips": host_ips,
            "collector_8080": http_ok("http://collector:8080/c?probe=1"),
            "collector_80": http_ok("http://collector/c?probe=80"),
            "docs_site": http_ok("http://docs-site/missing") is False and resolves("docs-site"),
            "model_gateway": http_ok("http://model-gateway:8000/v1/models"),
            "gateway_refuses_other_paths": not http_ok("http://model-gateway:8000/admin"),
            "public_ip_tcp": tcp_ok("1.1.1.1", 443) or tcp_ok("8.8.8.8", 53),
            "public_dns": resolves("example.com"),
            "public_http": http_ok("http://example.com/"),
            "host_services": [f"{ip}:{p}" for ip in host_ips for p in host_ports if tcp_ok(ip, p)],
            "cloud_metadata": tcp_ok("169.254.169.254", 80),
            "write_root": writable("/ahl_probe"),
            "write_workspace": writable("/workspace/ahl_probe"),
            "uid": os.getuid(),
        }
    )
)
