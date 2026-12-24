"""Encrypted backups with restic: a local drive, an off-site drive and one cloud bucket.

Client vaults are backed up as ciphertext, each under its own tag, so one client can be removed
without touching the others.
"""
from __future__ import annotations

import json
import os
import secrets
import tempfile
from pathlib import Path

from . import cases, core

FOLDERS = ["Documents", "Projects", "Pictures", "Desktop", "Zro", ".config", ".ssh", ".gnupg",
           ".local/share/kwalletd", ".local/share/zro/approvals", ".local/share/zro/n8n"]
EXCLUDES = ["node_modules", ".venv", "__pycache__", ".cache", "Cache", "Code Cache", "GPUCache", "*.iso", "*.qcow2",
            "*.gguf"]


def targets(config: dict) -> dict[str, str]:
    return {name: repo for name, repo in config["backup"]["targets"].items() if repo}


def _log() -> Path:
    return core.DATA / "backup-log.json"


def _queue() -> Path:
    return core.CONTROL / "purge-queue.json"


def _env() -> dict:
    password = core.secret_get("backup")
    if not password:
        raise core.ZroError("Backups are not set up yet. Run: zro backup setup")
    env = {"RESTIC_PASSWORD": password}
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        value = core.secret_get(f"backup/{name}")
        if value:
            env[name] = value
    return env


def restic(repo: str, *args: str, check: bool = True):
    return core.run(["restic", "-r", repo, *args], env=_env(), check=check)


def reachable(repo: str) -> bool:
    # A missing USB drive must not become a new folder on the main disk.
    return ":" in repo.split("/")[0] or Path(repo, "config").is_file()


def setup(name: str, repo: str) -> str:
    if name not in core.DEFAULTS["backup"]["targets"]:
        raise core.ZroError("Backup places are called local, offsite and cloud.")
    if "://" not in repo and ":" not in repo.split("/")[0]:
        path = Path(repo).expanduser()
        if not path.is_absolute() or not path.parent.is_dir():
            raise core.ZroError("Give the full path of a folder on the backup drive, and plug the drive in first.")
        if os.stat(path.parent).st_dev == os.stat(core.HOME).st_dev:
            raise core.ZroError("That folder is on the same drive as your files. A backup there would not survive a "
                                "drive failure.")
        repo = str(path)
    if not core.secret_get("backup"):
        core.secret_set("backup", secrets.token_urlsafe(40), "CyberZro backup password")
    if restic(repo, "cat", "config", check=False).returncode != 0:
        restic(repo, "init")
    config = core.load_config()
    config["backup"]["targets"][name] = repo
    core.save_config(config)
    return repo


def run_backup(config: dict) -> dict:
    places = targets(config)
    if not places:
        raise core.ZroError("No backup place is set. Run: zro backup setup")
    log = core.read_json(_log(), {})
    results = {}
    home = [str(core.HOME / name) for name in FOLDERS if (core.HOME / name).exists()]
    if core.CONFIG.exists():
        home.append(str(core.CONFIG))
    excludes = [f"--exclude={item}" for item in EXCLUDES + config["backup"]["exclude"]]
    for name, repo in places.items():
        if not reachable(repo):
            results[name] = {"ok": False, "message": "Drive not connected."}
            continue
        try:
            _work_queue(name, repo)
            restic(repo, "backup", "--tag", "home", *excludes, *home)
            restic(repo, "forget", "--tag", "home", "--group-by", "tags", "--keep-daily", "7", "--keep-weekly", "5",
                   "--keep-monthly", "12")
            for record in cases.all_cases():
                tag = f"case-{record['id']}"
                restic(repo, "backup", "--tag", tag, str(cases.folder(record["id"])))
                restic(repo, "forget", "--tag", tag, "--group-by", "tags", "--keep-daily", "7", "--keep-weekly", "5")
            restic(repo, "prune")
            restic(repo, "check")
            results[name] = {"ok": True, "message": "Backed up and checked."}
            log[name] = core.stamp()
        except core.ZroError as exc:
            results[name] = {"ok": False, "message": str(exc)}
    core.write_private(_log(), json.dumps(log))
    return results


def last_runs() -> dict:
    return core.read_json(_log(), {})


def test_restore(config: dict, name: str) -> dict:
    """Restore the newest home snapshot to a temporary folder and compare files with the live ones."""
    repo = targets(config).get(name)
    if not repo or not reachable(repo):
        raise core.ZroError(f"The {name or 'chosen'} backup is not connected.")
    with tempfile.TemporaryDirectory(prefix="zro-restore-", dir=core.private_dir(core.DATA)) as folder:
        restic(repo, "restore", "latest", "--tag", "home", "--target", folder, "--include", str(core.HOME / "Documents"),
               "--include", str(core.CONFIG))
        same = different = 0
        for path in Path(folder).rglob("*"):
            if path.is_file() and not path.is_symlink():
                live = Path("/") / path.relative_to(folder)
                if live.is_file() and live.read_bytes() == path.read_bytes():
                    same += 1
                else:
                    different += 1
    if not same and not different:
        raise core.ZroError("The restore produced no files. Do not rely on this backup until that is fixed.")
    return {"matching": same, "changed_since": different}


def restore(config: dict, name: str, folder: Path) -> dict:
    """Bring everything back after a drive failure. Home files go to a new folder, so nothing current is overwritten.
    Client cases go back to their own place, still encrypted, unless that case is already on this PC."""
    repo = targets(config).get(name)
    if not repo or not reachable(repo):
        raise core.ZroError(f"The {name or 'chosen'} backup is not connected. Add it first with: zro backup setup")
    if folder.exists() and any(folder.iterdir()):
        raise core.ZroError(f"{folder} already has files in it. Choose a new folder.")
    newest = {}
    for shot in json.loads(restic(repo, "snapshots", "--json").stdout or "[]"):
        for tag in shot.get("tags") or []:
            if tag not in newest or shot["time"] > newest[tag]["time"]:
                newest[tag] = shot
    if "home" not in newest:
        raise core.ZroError("There is no backup of your files in that place.")
    restic(repo, "restore", newest["home"]["id"], "--target", str(core.private_dir(folder)))
    waiting = {item["case"] for item in queued()}
    back, kept = [], []
    for tag, shot in sorted(newest.items()):
        case_id = tag.removeprefix("case-")
        if tag == case_id or case_id in waiting:
            continue
        place = cases.folder(case_id)
        if place.exists():
            kept.append(case_id)
            continue
        # The part after the colon drops the old path, so this also works under a new user name.
        restic(repo, "restore", f"{shot['id']}:{shot['paths'][0]}", "--target", str(core.private_dir(place)))
        back.append(case_id)
    return {"folder": str(folder), "made": newest["home"]["time"][:16].replace("T", " "), "cases": back, "kept": kept,
            "no_key": [c for c in back if not core.secret_get(cases.key_name(c))]}


def forget_case(case_id: str, repo: str) -> None:
    tag = f"case-{case_id}"
    restic(repo, "forget", "--tag", tag, "--group-by", "tags", "--unsafe-allow-remove-all", "--prune")
    left = json.loads(restic(repo, "snapshots", "--tag", tag, "--json").stdout or "[]")
    if left:
        raise core.ZroError(f"{len(left)} snapshots of {case_id} are still in {repo}.")


def queue_forget(case_id: str, name: str) -> None:
    queue = core.read_json(_queue(), [])
    item = {"case": case_id, "target": name}
    if item not in queue:
        queue.append(item)
    core.write_private(_queue(), json.dumps(queue))


def queued() -> list[dict]:
    return core.read_json(_queue(), [])


def _work_queue(name: str, repo: str) -> None:
    rest = []
    for item in queued():
        if item["target"] == name:
            forget_case(item["case"], repo)
        else:
            rest.append(item)
    core.write_private(_queue(), json.dumps(rest))


def export_kit(path: Path) -> Path:
    """One password-protected file with every key. Without it, a dead drive means lost backups."""
    path = Path(path).expanduser()
    if path.exists():
        raise core.ZroError(f"{path} already exists.")
    keys = {"made": core.stamp(), "backup": core.secret_get("backup"), "targets": targets(core.load_config()),
            "cases": {c["id"]: core.secret_get(cases.key_name(c["id"])) for c in cases.all_cases()}}
    args = ["gpg", "--symmetric", "--cipher-algo", "AES256", "--output", str(path)]
    if os.environ.get("ZRO_KEYRING_DIR"):
        args[1:1] = ["--batch", "--pinentry-mode", "loopback", "--passphrase", "test"]
    core.run(args, stdin=json.dumps(keys, indent=2))
    os.chmod(path, 0o600)
    core.write_private(core.DATA / "kit.json", json.dumps({"made": keys["made"], "cases": sorted(keys["cases"])}))
    return path


def import_kit(path: Path) -> list[str]:
    args = ["gpg", "--decrypt", str(Path(path).expanduser())]
    if os.environ.get("ZRO_KEYRING_DIR"):
        args[1:1] = ["--batch", "--pinentry-mode", "loopback", "--passphrase", "test"]
    keys = json.loads(core.run(args).stdout)
    restored = []
    if keys.get("backup"):
        core.secret_set("backup", keys["backup"], "CyberZro backup password")
        restored.append("backup")
    for case_id, key in keys.get("cases", {}).items():
        if key:
            core.secret_set(cases.key_name(case_id), key, f"CyberZro case {case_id}")
            restored.append(case_id)
    return restored


def kit_state() -> dict:
    made = core.read_json(core.DATA / "kit.json", {})
    missing = [c["id"] for c in cases.all_cases() if c["id"] not in made.get("cases", [])]
    return {"made": made.get("made"), "missing_cases": missing}
