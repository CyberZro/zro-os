"""Paths, settings, secrets and small helpers shared by every zro module."""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DATA = Path(os.environ.get("ZRO_DATA", HOME / ".local/share/zro"))
CONTROL = DATA / "control"          # approvals, login token, ledger. The assistant may never touch it.
CONFIG = Path(os.environ.get("ZRO_CONFIG", HOME / ".config/zro/config.json"))
SHARE = Path(os.environ.get("ZRO_SHARE", "/usr/share/zro"))
LIBEXEC = Path(os.environ.get("ZRO_LIBEXEC", "/usr/libexec/zro"))
WORK = HOME / "Zro"                 # the assistant may draft here without asking
CASES_MOUNT = HOME / "Cases"
CASES_DATA = DATA / "cases"

DEFAULTS = {
    "assistant": {
        "engine": "claude",
        "model": "",
        "local_model": "qwen4:35b-a3b",
        "local_url": "http://127.0.0.1:11434",
        "screen_control": False,
        "mcp": {"plasma": True, "make": False},
        "routine_tools": [],
        "approval_wait_minutes": 60,
    },
    "budget": {
        "monthly_limit_usd": 300,
        "warn_at": 0.8,
        "subscriptions": [
            {"name": "Claude", "monthly_usd": None},
            {"name": "ChatGPT", "monthly_usd": None},
            {"name": "Gemini", "monthly_usd": None},
        ],
    },
    "brief": {"ai_summary": True, "items_per_topic": 8},
    "retention": {"days": 90, "warn_days": 14},
    "backup": {
        "targets": {"local": "", "offsite": "", "cloud": ""},
        "exclude": [],
    },
    "phone": {"enabled": False, "server": "https://ntfy.sh", "topic": "", "reply_topic": ""},
    "center": {"port": 7717},
}


class ZroError(Exception):
    """An error with a message meant for the user."""


def now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(value: datetime | None = None) -> str:
    return (value or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_stamp(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def write_private(path: Path, text: str) -> None:
    """Write a file atomically, readable only by its owner."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".zro-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _merge(base: dict, extra: dict) -> dict:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config() -> dict:
    try:
        saved = read_json(CONFIG, {})
    except json.JSONDecodeError as exc:
        raise ZroError(f"{CONFIG} is not valid JSON (line {exc.lineno}). Fix it or move it aside.") from exc
    return _merge(copy.deepcopy(DEFAULTS), saved)


def save_config(config: dict) -> None:
    write_private(CONFIG, json.dumps(config, indent=2) + "\n")


def have(command: str) -> bool:
    return shutil.which(command) is not None


def run(args: list[str], *, stdin: str | None = None, env: dict | None = None, check: bool = True,
        timeout: float | None = None) -> subprocess.CompletedProcess:
    """Run a command without a shell and turn failures into readable errors."""
    try:
        result = subprocess.run(
            args, input=stdin, text=True, capture_output=True, timeout=timeout,
            env={**os.environ, **env} if env else None,
        )
    except FileNotFoundError as exc:
        raise ZroError(f"{args[0]} is not installed.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ZroError(f"{args[0]} did not finish within {timeout:.0f} seconds.") from exc
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise ZroError(f"{args[0]} failed: {detail[-1] if detail else f'exit code {result.returncode}'}")
    return result


# --- secrets -------------------------------------------------------------------------------------
# Keys live in the desktop keyring (KWallet) through the Secret Service. They are never written to
# a settings file. ZRO_KEYRING_DIR exists so the test suite can run without a desktop session.

def _test_keyring() -> Path | None:
    value = os.environ.get("ZRO_KEYRING_DIR")
    return Path(value) if value else None


def secret_set(name: str, value: str, label: str) -> None:
    folder = _test_keyring()
    if folder:
        write_private(folder / name.replace("/", "_"), value)
        return
    run(["secret-tool", "store", f"--label={label}", "application", "zro", "name", name], stdin=value)


def secret_get(name: str) -> str | None:
    folder = _test_keyring()
    if folder:
        path = folder / name.replace("/", "_")
        return path.read_text() if path.exists() else None
    result = run(["secret-tool", "lookup", "application", "zro", "name", name], check=False)
    return result.stdout.rstrip("\n") if result.returncode == 0 and result.stdout else None


def secret_delete(name: str) -> None:
    folder = _test_keyring()
    if folder:
        (folder / name.replace("/", "_")).unlink(missing_ok=True)
        return
    run(["secret-tool", "clear", "application", "zro", "name", name], check=False)


def notify(title: str, body: str, urgent: bool = False) -> None:
    if have("notify-send"):
        subprocess.Popen(
            ["notify-send", "--app-name=CyberZro", "--icon=cyberzro",
             f"--urgency={'critical' if urgent else 'normal'}", title, body],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
