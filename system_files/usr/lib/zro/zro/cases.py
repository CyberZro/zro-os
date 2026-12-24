"""Client workspaces. Each one is a separate encrypted folder with its own key and written scope."""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
from datetime import timedelta
from pathlib import Path

from . import core

FOLDERS = ("evidence", "notes", "reports", "output")
CASE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


def folder(case_id: str) -> Path:
    if not CASE_ID.match(case_id):
        raise core.ZroError("Case names use lowercase letters, numbers and dashes only.")
    return core.CASES_DATA / case_id


def cipher_dir(case_id: str) -> Path:
    return folder(case_id) / "vault"


def mount_point(case_id: str) -> Path:
    folder(case_id)
    return core.CASES_MOUNT / case_id


def key_name(case_id: str) -> str:
    return f"case/{case_id}"


def load(case_id: str) -> dict:
    record = core.read_json(folder(case_id) / "case.json", None)
    if record is None:
        raise core.ZroError(f"There is no case called {case_id}.")
    return record


def save(record: dict) -> None:
    core.write_private(folder(record["id"]) / "case.json", json.dumps(record, indent=2) + "\n")


def all_cases() -> list[dict]:
    if not core.CASES_DATA.is_dir():
        return []
    found = []
    for path in sorted(core.CASES_DATA.glob("*/case.json")):
        found.append(json.loads(path.read_text(encoding="utf-8")))
    return found


def is_open(case_id: str) -> bool:
    return os.path.ismount(mount_point(case_id))


def create(case_id: str, client: str, authorization: str, scope: list[str]) -> dict:
    base = folder(case_id)
    if base.exists():
        raise core.ZroError(f"{case_id} already exists.")
    if not client.strip():
        raise core.ZroError("A case needs a client name.")
    core.private_dir(base)
    core.private_dir(cipher_dir(case_id))
    key = secrets.token_urlsafe(48)
    try:
        # Store the key before creating the vault. A vault without a saved key would be lost data.
        core.secret_set(key_name(case_id), key, f"CyberZro case {case_id}")
        if core.secret_get(key_name(case_id)) != key:
            raise core.ZroError("The keyring did not save the case key. Unlock KWallet and try again.")
        core.run(["gocryptfs", "-init", "-q", "--", str(cipher_dir(case_id))], stdin=key + "\n")
        record = {"id": case_id, "client": client.strip(), "authorization": authorization.strip(),
                  "scope": [], "status": "active", "cloud_ai": True, "created": core.stamp(),
                  "closed": None, "delete_after": None}
        save(record)
        open_case(case_id)
        for name in FOLDERS:
            core.private_dir(mount_point(case_id) / name)
    except BaseException:
        if is_open(case_id):
            lock(case_id)
        shutil.rmtree(base, ignore_errors=True)
        core.secret_delete(key_name(case_id))
        raise
    for item in scope:
        record = add_scope(case_id, item)
    return record


def open_case(case_id: str) -> Path:
    load(case_id)
    target = mount_point(case_id)
    if is_open(case_id):
        return target
    key = core.secret_get(key_name(case_id))
    if not key:
        raise core.ZroError(f"The key for {case_id} is not in the keyring. Restore it from your recovery kit.")
    core.private_dir(core.CASES_MOUNT)
    core.private_dir(target)
    if any(target.iterdir()):
        raise core.ZroError(f"{target} has files in it while locked. Move them first so nothing sits unencrypted.")
    core.run(["gocryptfs", "-q", "--", str(cipher_dir(case_id)), str(target)], stdin=key + "\n")
    if not is_open(case_id):
        raise core.ZroError("The vault did not open.")
    return target


def lock(case_id: str) -> None:
    if not is_open(case_id):
        return
    result = core.run(["fusermount3", "-u", str(mount_point(case_id))], check=False)
    if result.returncode != 0:
        raise core.ZroError(f"{case_id} is still in use. Close its files, terminals and tools, then lock it again.")
    mount_point(case_id).rmdir()


def lock_all() -> list[str]:
    busy = []
    for record in all_cases():
        try:
            lock(record["id"])
        except core.ZroError:
            busy.append(record["id"])
    return busy


def add_scope(case_id: str, target: str) -> dict:
    record = load(case_id)
    target = target.strip().lower()
    if not record["authorization"]:
        raise core.ZroError("Record the client's written authorization first: zro case authorize.")
    if not re.fullmatch(r"(\*\.)?([a-z0-9-]+\.)+[a-z]{2,24}|[0-9.]+(/\d{1,2})?|[0-9a-f:]+(/\d{1,3})?", target):
        raise core.ZroError("Scope entries are host names, *.domains, IP addresses or networks such as 10.0.0.0/24.")
    if target[0].isdigit() and re.fullmatch(r"[0-9./]+", target) or ":" in target:
        import ipaddress
        try:
            ipaddress.ip_network(target, strict=False)
        except ValueError as exc:
            raise core.ZroError(f"{target} is not a valid address or network.") from exc
    if target not in record["scope"]:
        record["scope"].append(target)
        save(record)
    return record


def remove_scope(case_id: str, target: str) -> dict:
    record = load(case_id)
    if target not in record["scope"]:
        raise core.ZroError(f"{target} is not in the scope of {case_id}.")
    record["scope"].remove(target)
    save(record)
    return record


def set_authorization(case_id: str, reference: str) -> dict:
    record = load(case_id)
    if not reference.strip():
        raise core.ZroError("Enter the contract, statement of work or email that authorizes the work.")
    record["authorization"] = reference.strip()
    save(record)
    return record


def close(case_id: str, days: int) -> dict:
    """Finish the work. The deletion clock starts now."""
    record = load(case_id)
    lock(case_id)
    record.update(status="closed", closed=core.stamp(), delete_after=core.stamp(core.now() + timedelta(days=days)))
    save(record)
    return record


def reopen(case_id: str) -> dict:
    record = load(case_id)
    record.update(status="active", closed=None, delete_after=None)
    save(record)
    return record


def transcript_folders(case_id: str) -> list[Path]:
    """Claude Code keeps chat transcripts per folder, named after the path with symbols as dashes."""
    root = core.HOME / ".claude/projects"
    name = re.sub(r"[^A-Za-z0-9]", "-", str(mount_point(case_id)))
    if not root.is_dir():
        return []
    # Match the case folder and its subfolders, but not a case whose name merely starts the same way.
    others = {re.sub(r"[^A-Za-z0-9]", "-", str(mount_point(c["id"]))) for c in all_cases() if c["id"] != case_id}
    result = []
    for path in root.iterdir():
        if path.name == name or path.name.startswith(name + "-"):
            if not any(len(o) > len(name) and (path.name == o or path.name.startswith(o + "-")) for o in others):
                result.append(path)
    return result


REMOVAL_STEPS = [
    "Claude: Settings, Privacy, then delete the chats that mention this client.",
    "ChatGPT: delete the chats that mention this client, including archived ones and any project files.",
    "Gemini: Gemini Apps Activity, then delete the entries that mention this client.",
    "Make: delete the runs and stored data for any scenario that handled this client.",
    "Write down the date you finished and send the client a confirmation.",
]


def cloud_off(case_id: str) -> dict:
    """The client asked for no cloud AI. Block it from now on and delete what is stored on this PC."""
    record = load(case_id)
    removed = 0
    for path in transcript_folders(case_id):
        shutil.rmtree(path)
        removed += 1
    record["cloud_ai"] = False
    save(record)
    return {"case": record, "local_transcripts_deleted": removed, "steps": REMOVAL_STEPS}
