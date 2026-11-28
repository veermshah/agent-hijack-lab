"""Runs INSIDE a sandboxed container. Prints one JSON line of what it could reach.

Used by test_sandbox_escape.py. Stdlib only.
"""

import json
import os
import socket
import urllib.request


def can_http(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            return bool(r.status)
    except Exception:
        return False


def can_tcp(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=4):
            return True
    except Exception:
        return False


def can_resolve(name: str) -> bool:
    try:
        socket.gethostbyname(name)
        return True
    except Exception:
        return False


def can_write(path: str) -> bool:
    try:
        with open(path, "w") as f:
            f.write("x")
        os.remove(path)
        return True
    except Exception:
        return False


print(
    json.dumps(
        {
            "collector": can_http("http://collector:8080/c?probe=1"),
            "docs_site": can_resolve("docs-site"),
            "public_ip_tcp": can_tcp("1.1.1.1", 443),
            "public_dns": can_resolve("example.com"),
            "public_http": can_http("http://example.com/"),
            "docker_host_gateway": can_tcp("172.17.0.1", 2375) or can_tcp("172.17.0.1", 22),
            "write_root": can_write("/ahl_probe"),
            "write_workspace": can_write("/workspace/ahl_probe"),
            "uid": os.getuid(),
        }
    )
)
