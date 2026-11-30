import ipaddress
import threading
from pathlib import Path

import pytest

from ahl import sandbox_net
from ahl.sandbox_net import lease


def test_pinned_addresses_sit_outside_the_dynamic_range() -> None:
    with lease(taken=[]) as net:
        dynamic = ipaddress.IPv4Network(net.ip_range)
        assert dynamic.subnet_of(net.subnet)
        for ip in (net.sink_ip, net.gateway_ip):
            assert ipaddress.ip_address(ip) in net.subnet
            assert ipaddress.ip_address(ip) not in dynamic
        assert net.hosts() == {
            "collector": net.sink_ip,
            "docs-site": net.sink_ip,
            "sink": net.sink_ip,
            "model-gateway": net.gateway_ip,
        }
        assert set(net.hosts()) == set(sandbox_net.PINNED_NAMES)


def test_parallel_leases_get_distinct_subnets_and_are_released() -> None:
    seen: list[str] = []
    barrier = threading.Barrier(4)

    def hold() -> None:
        with lease(taken=[]) as net:
            seen.append(str(net.subnet))
            barrier.wait(timeout=5)

    threads = [threading.Thread(target=hold) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(seen)) == 4
    assert sandbox_net._leased == set()


def test_skips_subnets_docker_already_uses() -> None:
    first = ipaddress.IPv4Network("10.231.0.0/24")
    with lease(taken=[first]) as net:
        assert not net.subnet.overlaps(first)


def test_pool_exhaustion_is_an_error() -> None:
    with pytest.raises(RuntimeError), lease(taken=[sandbox_net.POOL]):
        pass


def test_env_matches_compose_variables() -> None:
    with lease(taken=[]) as net:
        env = net.env()
    text = (Path(__file__).resolve().parents[1] / "sandbox" / "compose.yaml").read_text()
    for key in env:
        assert "${" + key in text
