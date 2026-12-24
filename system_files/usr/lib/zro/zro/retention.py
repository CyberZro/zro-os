"""Delete closed cases after the retention period, but only after you confirm by typing the name."""
from __future__ import annotations

import json
import shutil

from . import backup, cases, core


def review(config: dict) -> dict:
    warn, due = [], []
    for record in cases.all_cases():
        if not record["delete_after"]:
            continue
        days = (core.parse_stamp(record["delete_after"]) - core.now()).total_seconds() / 86400
        if days <= 0:
            due.append({**record, "days_left": 0})
        elif days <= config["retention"]["warn_days"]:
            warn.append({**record, "days_left": int(days) + 1})
    return {"warn": warn, "due": due}


def purge(case_id: str, typed: str, config: dict) -> dict:
    record = cases.load(case_id)
    if typed != case_id:
        raise core.ZroError("The name you typed does not match, so nothing was deleted.")
    if record["status"] != "closed":
        raise core.ZroError("Close the case first.")
    cases.lock(case_id)
    done, waiting = [], []
    for name, repo in backup.targets(config).items():
        try:
            if not backup.reachable(repo):
                raise core.ZroError("Drive not connected.")
            backup.forget_case(case_id, repo)
            done.append(name)
        except core.ZroError:
            backup.queue_forget(case_id, name)
            waiting.append(name)
    for path in cases.transcript_folders(case_id):
        shutil.rmtree(path)
    # The key goes before the files. Any leftover encrypted blocks are unreadable without it.
    core.secret_delete(cases.key_name(case_id))
    if core.secret_get(cases.key_name(case_id)):
        raise core.ZroError("The case key could not be deleted from the keyring, so the files were kept.")
    shutil.rmtree(cases.folder(case_id))
    log = core.read_json(core.DATA / "deletions.json", [])
    entry = {"case": case_id, "deleted": core.stamp(), "backups_cleared": done, "backups_waiting": waiting}
    core.write_private(core.DATA / "deletions.json", json.dumps(log + [entry], indent=2))
    kit = core.read_json(core.DATA / "kit.json", {})
    entry["kit_warning"] = case_id in kit.get("cases", [])
    return entry


def daily(config: dict) -> dict:
    found = review(config)
    if found["due"]:
        core.notify("Client cases ready to delete", ", ".join(c["id"] for c in found["due"]), urgent=True)
    elif found["warn"]:
        core.notify("Client cases near their deletion date",
                    ", ".join(f"{c['id']} ({c['days_left']} days)" for c in found["warn"]))
    return found
