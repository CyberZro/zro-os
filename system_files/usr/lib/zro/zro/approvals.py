"""The approval queue. Every request, decision and method is kept as a log."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import stat
import time
from datetime import timedelta
from pathlib import Path

from . import core

GRANTS = Path("/run/zro/grants")

SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, created TEXT NOT NULL, expires TEXT NOT NULL, level TEXT NOT NULL,
  tool TEXT NOT NULL, summary TEXT NOT NULL, reason TEXT NOT NULL, detail TEXT NOT NULL,
  digest TEXT NOT NULL, case_id TEXT NOT NULL DEFAULT '', session TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending', decided TEXT, method TEXT);
CREATE TABLE IF NOT EXISTS session_rules (session TEXT NOT NULL, rule TEXT NOT NULL, PRIMARY KEY (session, rule));
"""


def connect() -> sqlite3.Connection:
    core.private_dir(core.CONTROL)
    path = core.CONTROL / "approvals.db"
    db = sqlite3.connect(path, timeout=15, isolation_level=None)
    os.chmod(path, 0o600)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


def digest_of(approval_id: str, tool: str, detail: dict, cwd: str, case_id: str) -> str:
    """Tie an approval to the exact request, so it cannot be reused for a different one."""
    text = json.dumps([approval_id, tool, detail, cwd, case_id], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def session_rule(tool: str, detail: dict) -> str:
    if tool in {"Write", "Edit", "MultiEdit", "NotebookEdit"}:
        target = os.path.realpath(os.path.expanduser(str(detail.get("file_path") or detail.get("notebook_path") or "")))
        return f"edit:{os.path.dirname(target)}"
    if tool in {"Bash", "Monitor"}:
        return f"command:{detail.get('command', '')}"
    return f"tool:{tool}:{json.dumps(detail, sort_keys=True)}"


def create(tool: str, detail: dict, summary: str, reason: str, level: str, cwd: str, case_id: str,
           session: str, minutes: int) -> dict:
    approval_id = secrets.token_hex(6)
    row = {
        "id": approval_id, "created": core.stamp(), "expires": core.stamp(core.now() + timedelta(minutes=minutes)),
        "level": level, "tool": tool, "summary": summary, "reason": reason,
        "detail": json.dumps({"input": detail, "cwd": cwd}), "digest": digest_of(approval_id, tool, detail, cwd, case_id),
        "case_id": case_id, "session": session,
    }
    with connect() as db:
        db.execute("INSERT INTO approvals (id,created,expires,level,tool,summary,reason,detail,digest,case_id,session) "
                   "VALUES (:id,:created,:expires,:level,:tool,:summary,:reason,:detail,:digest,:case_id,:session)", row)
    return row


def get(approval_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
    return dict(row) if row else None


def expire_old() -> None:
    with connect() as db:
        db.execute("UPDATE approvals SET status='expired', decided=? WHERE status='pending' AND expires<?",
                   (core.stamp(), core.stamp()))


def pending() -> list[dict]:
    expire_old()
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM approvals WHERE status='pending' ORDER BY created")]


def history(limit: int = 50) -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM approvals WHERE status!='pending' ORDER BY decided DESC LIMIT ?", (limit,))]


def grant_path(approval_id: str) -> Path:
    return GRANTS / str(os.getuid()) / approval_id


def has_grant(row: dict) -> bool:
    """True only if the root helper wrote a matching grant after a password check."""
    path = grant_path(row["id"])
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return False
    with os.fdopen(fd) as handle:
        info = os.fstat(handle.fileno())
        if info.st_uid != 0 or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
            return False
        return secrets.compare_digest(handle.read().strip(), row["digest"])


def request_grant(row: dict) -> None:
    """Ask for the password. The system dialog shows the summary, not only an ID."""
    text = "".join(c if c.isprintable() else " " for c in row["summary"])[:180]
    result = core.run(["pkexec", str(core.LIBEXEC / "zro-approve"), row["id"], row["digest"], text],
                      check=False, timeout=180)
    if result.returncode != 0:
        raise core.ZroError("The password check was cancelled or failed. Nothing was approved.")


def decide(approval_id: str, approve: bool, method: str, for_session: bool = False) -> dict:
    expire_old()
    row = get(approval_id)
    if not row:
        raise core.ZroError("That request does not exist.")
    if row["status"] != "pending":
        raise core.ZroError(f"That request was already {row['status']}.")
    if approve and row["level"] == "strong":
        if method == "phone":
            raise core.ZroError("This one needs your password on the PC.")
        if not has_grant(row):
            request_grant(row)
            if not has_grant(row):
                raise core.ZroError("The password check did not produce a valid grant.")
        method += "+password"
    with connect() as db:
        changed = db.execute("UPDATE approvals SET status=?, decided=?, method=? WHERE id=? AND status='pending'",
                             ("approved" if approve else "denied", core.stamp(), method, approval_id)).rowcount
        if not changed:
            raise core.ZroError("That request was decided somewhere else first.")
        if approve and for_session and row["level"] == "ask" and row["session"]:
            detail = json.loads(row["detail"])["input"]
            db.execute("INSERT OR IGNORE INTO session_rules VALUES (?,?)",
                       (row["session"], session_rule(row["tool"], detail)))
    return get(approval_id) or {}


def allowed_for_session(session: str, tool: str, detail: dict) -> bool:
    if not session:
        return False
    with connect() as db:
        return db.execute("SELECT 1 FROM session_rules WHERE session=? AND rule=?",
                          (session, session_rule(tool, detail))).fetchone() is not None


def wait(row: dict, poll: float = 0.4) -> tuple[bool, str]:
    """Block until someone decides. No answer means no."""
    while True:
        current = get(row["id"])
        if not current:
            return False, "The request disappeared from the queue."
        if current["status"] == "approved":
            if current["digest"] != row["digest"]:
                return False, "The request changed after it was filed."
            if row["level"] == "strong" and not has_grant(row):
                return False, "The password check could not be verified."
            return True, f"Approved by the user ({current['method']})."
        if current["status"] in {"denied", "expired"}:
            return False, "The user said no." if current["status"] == "denied" else "Nobody answered in time."
        if core.stamp() > row["expires"]:
            expire_old()
            continue
        time.sleep(poll)
