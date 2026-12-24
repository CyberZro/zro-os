"""Client side of the VPN. The root helper does the work after a password check."""
from __future__ import annotations

import json
from pathlib import Path

from . import core

STATE = Path("/run/zro/vpn.json")


def helper(*args: str, stdin: str | None = None) -> str:
    return core.run(["pkexec", str(core.LIBEXEC / "zro-vpn"), *args], stdin=stdin, timeout=180).stdout.strip()


def import_config(path: Path) -> str:
    path = Path(path).expanduser()
    if not path.is_file():
        raise core.ZroError(f"{path} was not found. Download a WireGuard file from your VPN provider.")
    return helper("import", stdin=path.read_text(encoding="utf-8"))


def state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (FileNotFoundError, PermissionError, json.JSONDecodeError):
        return {"configured": False, "killswitch": False, "paused_until": None}
