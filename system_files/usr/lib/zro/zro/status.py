"""Plain checks of what is set up and what needs attention. Nothing here is estimated."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import __version__, approvals, apps, assistant, backup, budget, cases, core, retention, vpn

OK, FIX, UNKNOWN = "ok", "attention", "unknown"


def _check(name: str, state: str, detail: str, fix: str = "", advice: str = "") -> dict:
    """fix is a command to run. advice is for steps no command can do."""
    return {"name": name, "state": state, "detail": detail, "fix": fix, "advice": advice}


def secure_boot() -> dict:
    if not core.have("mokutil"):
        return _check("Secure Boot", UNKNOWN, "Could not check.")
    text = core.run(["mokutil", "--sb-state"], check=False).stdout
    if "enabled" in text:
        return _check("Secure Boot", OK, "On.")
    return _check("Secure Boot", FIX, "Off.",
                  advice="Turn it on in the BIOS, then run: ujust enroll-secure-boot-key")


def disk() -> dict:
    result = core.run(["lsblk", "-J", "-o", "NAME,TYPE,MOUNTPOINTS"], check=False)
    try:
        tree = json.loads(result.stdout)["blockdevices"]
    except (ValueError, KeyError):
        return _check("Disk encryption", UNKNOWN, "Could not check.")

    def encrypted(nodes: list, inside: bool = False) -> bool:
        for node in nodes:
            here = inside or node.get("type") == "crypt"
            if here and any(m in ("/", "/sysroot", "/var", "/var/home") for m in node.get("mountpoints") or [] if m):
                return True
            if encrypted(node.get("children") or [], here):
                return True
        return False
    if encrypted(tree):
        return _check("Disk encryption", OK, "On.")
    return _check("Disk encryption", FIX, "The system drive is not encrypted.",
                  advice="This can only be chosen during installation. Reinstall with encryption ticked.")


def selinux() -> dict:
    try:
        on = Path("/sys/fs/selinux/enforce").read_text().strip() == "1"
    except OSError:
        return _check("App isolation (SELinux)", UNKNOWN, "Could not check.")
    return _check("App isolation (SELinux)", OK if on else FIX, "On." if on else "Off.", "" if on else "sudo setenforce 1")


def updates() -> dict:
    """GitHub pauses scheduled builds after 60 quiet days, and then updates stop without any error on this PC."""
    try:
        age = (core.now().date() - date.fromisoformat((core.SHARE / "built").read_text().strip())).days
    except (OSError, ValueError):
        return _check("System updates", UNKNOWN, "Could not check.")
    if age <= 14:
        return _check("System updates", OK, f"This version was built {age} days ago." if age > 1 else "This version is new.")
    return _check("System updates", FIX, f"This version was built {age} days ago.",
                  advice="Restart to apply any waiting update. If this stays, open Actions on GitHub and run Build system.")


def vpn_check() -> dict:
    state = vpn.state()
    if not state.get("configured"):
        return _check("VPN", FIX, "Not set up.", "zro vpn import FILE")
    if state.get("paused_until"):
        return _check("VPN", FIX, f"Kill switch paused until {state['paused_until']}.", "zro vpn on")
    if not state.get("killswitch"):
        return _check("VPN", FIX, "Kill switch is off.", "zro vpn on")
    up = Path("/sys/class/net/zrovpn").exists()
    return _check("VPN", OK if up else FIX, "Connected, kill switch on." if up else
                  "Disconnected. The kill switch is blocking internet traffic.", "" if up else "nmcli connection up zrovpn")


def backup_check(config: dict) -> dict:
    places = backup.targets(config)
    if not places:
        return _check("Backups", FIX, "Not set up.", "zro backup setup")
    last = backup.last_runs()
    missing = [n for n in core.DEFAULTS["backup"]["targets"] if n not in places]
    old = [n for n in places if n not in last or (core.now() - core.parse_stamp(last[n])).days >= (2 if n == "cloud" else 8)]
    if old:
        return _check("Backups", FIX, f"No recent backup: {', '.join(old)}.", "zro backup run")
    if missing:
        return _check("Backups", FIX, f"Still to add: {', '.join(missing)}.", "zro backup setup")
    return _check("Backups", OK, "All three places are current.")


def kit_check() -> dict:
    state = backup.kit_state()
    if not state["made"]:
        return _check("Recovery kit", FIX, "Not made. If this drive fails, encrypted backups and cases could not be opened.",
                      "zro keys export FILE")
    if state["missing_cases"]:
        return _check("Recovery kit", FIX, f"Does not include: {', '.join(state['missing_cases'])}.", "zro keys export FILE")
    return _check("Recovery kit", OK, f"Made {state['made'][:10]}.")


def assistant_check(config: dict) -> dict:
    if not core.have("claude"):
        return _check("Zro assistant", FIX, "Claude Code is not installed.", "zro setup")
    if not (core.HOME / ".claude/.credentials.json").exists() and config["assistant"]["engine"] == "claude":
        return _check("Zro assistant", FIX, "Claude is not signed in.", "claude auth login")
    return _check("Zro assistant", OK, "Ready.")


def local_check(config: dict) -> dict:
    ready, problem = assistant.local_ready(config)
    return _check("Local model", OK if ready else FIX, "Ready." if ready else problem.rsplit(". ", 1)[0] + ".",
                  "" if ready else problem.rsplit(": ", 1)[-1])


def everything(config: dict) -> dict:
    kept = retention.review(config)
    return {
        "version": __version__,
        "checks": [assistant_check(config), local_check(config), vpn_check(), backup_check(config), kit_check(),
                   updates(), disk(), secure_boot(), selinux()],
        "budget": budget.summary(config),
        "approvals": len(approvals.pending()),
        "cases": [{"id": c["id"], "client": c["client"], "status": c["status"], "open": cases.is_open(c["id"])}
                  for c in cases.all_cases()],
        "deletions": {"due": [c["id"] for c in kept["due"]],
                      "soon": [{"id": c["id"], "days_left": c["days_left"]} for c in kept["warn"]],
                      "waiting": backup.queued()},
    }


def app_list() -> list[dict]:
    have = apps.installed()
    return [{**a, "installed": a["id"] in have} for a in apps.catalog()]
