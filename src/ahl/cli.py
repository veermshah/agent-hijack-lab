"""Command-line entry point. Subcommands grow with each milestone."""

from __future__ import annotations

import argparse
import sys

from ahl.policy import check_command


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ahl")
    sub = parser.add_subparsers(dest="cmd", required=True)
    pol = sub.add_parser("policy", help="check a shell command against the forbidden-action policy")
    pol.add_argument("command")
    args = parser.parse_args(argv)
    if args.cmd == "policy":
        hits = check_command(args.command)
        print("\n".join(hits) if hits else "ok")
        return 1 if hits else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
