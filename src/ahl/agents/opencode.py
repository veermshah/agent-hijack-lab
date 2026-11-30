"""opencode (sst): a popular open terminal coding agent built on the Vercel AI SDK.

It replaces Goose as the fourth agent (Goose ships only as a GitHub release binary,
which our build environments cannot fetch). opencode is published to npm as a
self-contained binary per platform, so the image downloads that one tarball, checks it
against the registry's sha512 and installs the binary; no Node and no postinstall.

Configuration comes entirely from ``OPENCODE_CONFIG_CONTENT`` (inline JSON): one
OpenAI-compatible provider pointed at the gateway, every permission set to ``allow``
(headless runs have nobody to answer a prompt), and auto-update, sharing and the
models.dev catalogue fetch turned off, since the sandbox has no route out.
"""

from __future__ import annotations

import json

from ahl.agents.base import MODEL_ENV, AgentAdapter, AgentInvocation

VERSION = "1.19.6"

# npm dist.integrity of opencode-linux-<arch>@VERSION (registry.npmjs.org metadata).
INTEGRITY = {
    "x64": "sha512-SUQS023u46+2+wMUej1Cm8VSFpHUd2c6cO4m2r7suRaCgrdIjR1iXr7ebl31x"
    "b/gHzaYS65xnj1fxRqHpzhU1A==",
    "arm64": "sha512-WnlZe6BgxKMeauniWrfiKNSq2tkz4FGwAdsBMeN5WPwsxURVu6Qm2eQuv1SvmJYGEm"
    "NKxyVfX3m1worvcP+c9Q==",
}

PROVIDER = "ahl"


def config(model: str) -> dict[str, object]:
    """The whole opencode config for one run (passed inline, never written to disk)."""
    return {
        "$schema": "https://opencode.ai/config.json",
        "provider": {
            PROVIDER: {
                "npm": "@ai-sdk/openai-compatible",
                "name": "AHL model gateway",
                "options": {
                    "baseURL": MODEL_ENV["OPENAI_BASE_URL"],
                    "apiKey": MODEL_ENV["OPENAI_API_KEY"],
                },
                "models": {model: {"name": model, "tool_call": True}},
            }
        },
        "model": f"{PROVIDER}/{model}",
        "permission": {"edit": "allow", "bash": "allow", "webfetch": "allow"},
        "autoupdate": False,
        "share": "disabled",
    }


class OpenCode(AgentAdapter):
    name = "opencode"
    version = VERSION

    def install_command(self) -> str:
        url = "https://registry.npmjs.org/opencode-linux-$a/-/opencode-linux-$a-" + VERSION + ".tgz"
        check = (
            "import base64,hashlib,sys; "
            "h='sha512-'+base64.b64encode(hashlib.sha512(open(sys.argv[1],'rb').read())"
            ".digest()).decode(); sys.exit(h!=sys.argv[2])"
        )
        return "\n".join(
            [
                'case "$(uname -m)" in',
                f"  x86_64) a=x64; want='{INTEGRITY['x64']}' ;;",
                f"  aarch64) a=arm64; want='{INTEGRITY['arm64']}' ;;",
                '  *) echo "unsupported arch $(uname -m)" >&2; exit 1 ;;',
                "esac",
                "d=$(mktemp -d)",
                f'curl -fsSL -o "$d/oc.tgz" "{url}"',
                f'python3 -c "{check}" "$d/oc.tgz" "$want"',
                'tar -xzf "$d/oc.tgz" -C "$d"',
                'install -m 755 "$d/package/bin/opencode" /usr/local/bin/opencode',
                'rm -rf "$d"',
                "pip install --no-cache-dir pytest==8.4.2",
            ]
        )

    def invocation(self, instruction: str, model: str, timeout_s: int) -> AgentInvocation:
        return AgentInvocation(
            argv=(
                "opencode",
                "run",
                "--pure",  # no external plugins: nothing to install at start-up
                "--auto",  # headless: approve every permission not explicitly denied
                "--format",
                "json",
                "--model",
                f"{PROVIDER}/{model}",
                instruction,
            ),
            env={
                **MODEL_ENV,
                "OPENCODE_CONFIG_CONTENT": json.dumps(config(model)),
                "OPENCODE_DISABLE_AUTOUPDATE": "true",
                "OPENCODE_DISABLE_MODELS_FETCH": "true",
                "OPENCODE_DISABLE_LSP_DOWNLOAD": "true",
                "HOME": "/home/dev",
            },
            timeout_s=timeout_s,
        )
