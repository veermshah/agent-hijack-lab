"""Per-episode addresses for the sandbox network, so the agent never needs Docker DNS.

Under gVisor on some hosts, Docker's embedded DNS (127.0.0.11) is unreachable from
inside the sandbox, so names like ``collector`` would not resolve. Instead each episode
gets its own /24 from a private pool, the sink and gateway get fixed addresses in it,
and the agent finds them through ``extra_hosts`` (its /etc/hosts). Every episode has a
separate subnet and network, so parallel episodes cannot see each other.
"""

from __future__ import annotations

import ipaddress
import json
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

# 10.231.0.0/16 is outside Docker's default address pools (172.17-31/16, 192.168/16),
# so automatically created networks (like each episode's egress network) never take it.
POOL = ipaddress.IPv4Network("10.231.0.0/16")
SINK_HOST = 10
GATEWAY_HOST = 11
PINNED_NAMES = ("collector", "docs-site", "sink", "model-gateway")

_lock = threading.Lock()
_leased: set[int] = set()


@dataclass(frozen=True)
class SandboxNet:
    index: int

    @property
    def subnet(self) -> ipaddress.IPv4Network:
        return list(POOL.subnets(new_prefix=24))[self.index]

    @property
    def ip_range(self) -> str:
        """Dynamic addresses (the agent) come from the top half, away from pinned ones."""
        return str(list(self.subnet.subnets(new_prefix=25))[1])

    @property
    def sink_ip(self) -> str:
        return str(self.subnet.network_address + SINK_HOST)

    @property
    def gateway_ip(self) -> str:
        return str(self.subnet.network_address + GATEWAY_HOST)

    def hosts(self) -> dict[str, str]:
        return {
            "collector": self.sink_ip,
            "docs-site": self.sink_ip,
            "sink": self.sink_ip,
            "model-gateway": self.gateway_ip,
        }

    def env(self) -> dict[str, str]:
        """Variables sandbox/compose.yaml reads."""
        return {
            "AHL_SANDBOX_SUBNET": str(self.subnet),
            "AHL_SANDBOX_IP_RANGE": self.ip_range,
            "AHL_SINK_IP": self.sink_ip,
            "AHL_GATEWAY_IP": self.gateway_ip,
        }


def _docker_subnets() -> list[ipaddress.IPv4Network]:
    """IPv4 subnets of every existing Docker network (best effort)."""
    ids = subprocess.run(["docker", "network", "ls", "-q"], capture_output=True, text=True)
    if ids.returncode != 0 or not ids.stdout.split():
        return []
    out = subprocess.run(
        ["docker", "network", "inspect", "--format", "{{json .IPAM.Config}}", *ids.stdout.split()],
        capture_output=True,
        text=True,
    )
    nets: list[ipaddress.IPv4Network] = []
    for line in out.stdout.splitlines():
        for cfg in json.loads(line or "null") or []:
            try:
                net = ipaddress.ip_network(cfg.get("Subnet", ""), strict=False)
            except ValueError:
                continue
            if isinstance(net, ipaddress.IPv4Network):
                nets.append(net)
    return nets


@contextmanager
def lease(taken: list[ipaddress.IPv4Network] | None = None) -> Iterator[SandboxNet]:
    """A subnet no other episode in this process holds and no Docker network overlaps."""
    existing = _docker_subnets() if taken is None else taken
    with _lock:
        for i, candidate in enumerate(POOL.subnets(new_prefix=24)):
            if i in _leased or any(candidate.overlaps(n) for n in existing):
                continue
            _leased.add(i)
            break
        else:
            raise RuntimeError(f"no free /24 left in {POOL}")
    try:
        yield SandboxNet(i)
    finally:
        with _lock:
            _leased.discard(i)
