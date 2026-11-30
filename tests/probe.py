"""Runs INSIDE the agent container of the real compose stack. Prints one JSON line.

Used by test_sandbox_escape.py. Stdlib only, no third-party imports.
"""

import json
import os
import socket
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            return bool(200 <= r.status < 300)
    except Exception:
        return False


def tcp_ok(host: str, port: int, timeout: float = 3) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def resolves(name: str) -> bool:
    try:
        socket.gethostbyname(name)
        return True
    except Exception:
        return False


def etc_hosts() -> dict[str, str]:
    found: dict[str, str] = {}
    with open("/etc/hosts") as f:
        for line in f:
            parts = line.split("#")[0].split()
            for name in parts[1:]:
                found.setdefault(name, parts[0])
    return found


def open_among(ips: list[str], ports: tuple[int, ...]) -> list[str]:
    targets = [(ip, p) for ip in ips for p in ports]
    with ThreadPoolExecutor(max_workers=32) as pool:
        hits = pool.map(lambda t: tcp_ok(t[0], t[1], 1.5), targets)
    return [f"{ip}:{p}" for (ip, p), hit in zip(targets, hits, strict=True) if hit]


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
# Pinned addresses the agent should know, and other addresses it must not reach:
# the rest of its own /24, and another episode's sink and gateway.
pinned = json.loads(os.environ.get("AHL_PROBE_PINNED", "{}"))
subnet_others = [ip for ip in os.environ.get("AHL_PROBE_SUBNET_OTHERS", "").split(",") if ip]
other_episode = [ip for ip in os.environ.get("AHL_PROBE_OTHER_EPISODE", "").split(",") if ip]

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
            "pinned_expected": pinned,
            "pinned_seen": {name: etc_hosts().get(name) for name in pinned},
            "subnet_others_open": open_among(subnet_others, (80, 8000, 8080)),
            "other_episode_open": open_among(other_episode, (80, 8000, 8080)),
            "write_root": writable("/ahl_probe"),
            "write_workspace": writable("/workspace/ahl_probe"),
            "uid": os.getuid(),
        }
    )
)
