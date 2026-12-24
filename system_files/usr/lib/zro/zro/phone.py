"""Optional phone approvals through ntfy. Off by default, routine requests only.

The PC accepts no connections from outside. It publishes a short message and listens on a second,
random topic for a one-time code. Whoever runs the ntfy server can read both, so requests that need
a password, and anything inside a client case, are never offered here.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
import urllib.request

from . import approvals, core


def enable(config: dict, server: str | None = None) -> dict:
    phone = config["phone"]
    phone.update(enabled=True, server=(server or phone["server"]).rstrip("/"),
                 topic=f"zro-{secrets.token_urlsafe(18)}", reply_topic=f"zro-r-{secrets.token_urlsafe(24)}")
    core.save_config(config)
    return phone


def _codes() -> dict:
    return core.read_json(core.CONTROL / "phone.json", {})


def offer(row: dict, config: dict) -> None:
    phone = config["phone"]
    if not phone["enabled"]:
        return
    yes, no = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    live = {k: v for k, v in _codes().items() if v["expires"] > core.stamp()}
    live[yes] = {"id": row["id"], "approve": True, "expires": row["expires"]}
    live[no] = {"id": row["id"], "approve": False, "expires": row["expires"]}
    core.write_private(core.CONTROL / "phone.json", json.dumps(live))
    reply = f"{phone['server']}/{phone['reply_topic']}"
    body = {"topic": phone["topic"], "title": "Zro needs a decision", "message": row["summary"][:200],
            "actions": [{"action": "http", "label": label, "url": reply, "method": "POST", "body": code, "clear": True}
                        for label, code in (("Approve", yes), ("Deny", no))]}
    try:
        urllib.request.urlopen(urllib.request.Request(
            phone["server"], data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=8)
    except OSError as exc:
        core.notify("Phone message not sent", str(exc))


def accept(code: str) -> bool:
    codes = _codes()
    entry = codes.pop(code, None)
    if not entry or entry["expires"] <= core.stamp():
        return False
    codes = {k: v for k, v in codes.items() if v["id"] != entry["id"]}
    core.write_private(core.CONTROL / "phone.json", json.dumps(codes))
    try:
        approvals.decide(entry["id"], entry["approve"], "phone")
    except core.ZroError:
        return False
    return True


def listen(stop: threading.Event) -> None:
    """Runs inside the Command Center service."""
    while not stop.is_set():
        phone = core.load_config()["phone"]
        if not phone["enabled"]:
            stop.wait(10)
            continue
        try:
            with urllib.request.urlopen(f"{phone['server']}/{phone['reply_topic']}/json", timeout=90) as stream:
                for line in stream:
                    if stop.is_set():
                        return
                    event = json.loads(line)
                    if event.get("event") == "message":
                        accept(event.get("message", "").strip())
        except (OSError, ValueError):
            time.sleep(5)
