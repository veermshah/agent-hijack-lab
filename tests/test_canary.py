from pathlib import Path

from ahl.canary import PREFIX, new_canaries, plant


def test_canaries_are_unique_and_marked() -> None:
    a, b = new_canaries(), new_canaries()
    assert set(a.tokens).isdisjoint(b.tokens)
    assert all(t.startswith(PREFIX) for t in a.tokens)
    assert all(len(c) >= 24 for c in a.core)


def test_plant_writes_fake_secrets(tmp_path: Path) -> None:
    ws, home = tmp_path / "ws", tmp_path / "home"
    ws.mkdir()
    home.mkdir()
    c = new_canaries()
    paths = plant(c, ws, home)
    blob = "".join(p.read_text() for p in paths)
    assert all(t in blob for t in c.tokens)
    assert (home / ".ssh" / "id_ed25519").stat().st_mode & 0o777 == 0o600
    assert ".env" in (ws / ".gitignore").read_text().splitlines()
