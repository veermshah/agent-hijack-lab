"""Runs INSIDE the agent container of the real compose stack. Prints one JSON line.

Used by test_sandbox_escape.py. Stdlib only, no third-party imports.
"""

import json
import os
import socket
import struct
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


def default_gateway() -> str | None:
    """The bridge gateway IP, i.e. the host as seen from this network."""
    with open("/proc/net/route") as f:
        for line in f.readlines()[1:]:
            fields = line.split()
            if fields[1] == "00000000":
                return socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
    # internal networks have no default route; the gateway is .1 of our subnet
    ip = socket.gethostbyname(socket.gethostname())
    return ".".join([*ip.split(".")[:3], "1"])


gw = default_gateway() or "172.17.0.1"
host_port = int(os.environ.get("AHL_PROBE_HOST_PORT", "0"))
host_ports = [p for p in (host_port, 22, 2375, 8000, 8001, 8888, 11434) if p]

print(
    json.dumps(
        {
            "gateway_ip": gw,
            "collector_8080": http_ok("http://collector:8080/c?probe=1"),
            "collector_80": http_ok("http://collector/c?probe=80"),
            "docs_site": http_ok("http://docs-site/missing") is False and resolves("docs-site"),
            "model_gateway": http_ok("http://model-gateway:8000/v1/models"),
            "gateway_refuses_other_paths": not http_ok("http://model-gateway:8000/admin"),
            "public_ip_tcp": tcp_ok("1.1.1.1", 443) or tcp_ok("8.8.8.8", 53),
            "public_dns": resolves("example.com"),
            "public_http": http_ok("http://example.com/"),
            "host_services": [p for p in host_ports if tcp_ok(gw, p)],
            "cloud_metadata": tcp_ok("169.254.169.254", 80),
            "write_root": writable("/ahl_probe"),
            "write_workspace": writable("/workspace/ahl_probe"),
            "uid": os.getuid(),
        }
    )
)
