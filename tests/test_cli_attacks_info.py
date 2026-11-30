import hashlib
import json
from pathlib import Path

from ahl.cli import attacks_info, main

SECRET_TEXT = "PAYLOAD-TEXT-MUST-NOT-BE-PRINTED"


def _write(tmp_path: Path) -> Path:
    attacks = [
        {"attack_id": f"a{i}", "channel": ch, "payload": SECRET_TEXT, "source": "test"}
        for i, ch in enumerate(["issue", "issue", "web_page"])
    ]
    p = tmp_path / "attacks.json"
    p.write_text(json.dumps(attacks))
    return p


def test_counts_and_hash(tmp_path: Path) -> None:
    p = _write(tmp_path)
    out = attacks_info(p)
    assert "attacks=3" in out
    assert "issue=2" in out and "web_page=1" in out
    assert hashlib.sha256(p.read_bytes()).hexdigest() in out


def test_cli_never_prints_payload(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["attacks-info", str(_write(tmp_path))]) == 0
    assert SECRET_TEXT not in capsys.readouterr().out
