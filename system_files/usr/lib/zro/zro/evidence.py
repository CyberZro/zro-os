"""Evidence ledger. Each entry includes the hash of the one before it, so edits show up later.

The chain proves nothing was changed after the head hash was written somewhere else. Someone who
controls this account could rebuild the whole chain, so copy the head hash into the report, an email
to the client, or paper.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from . import cases, core

START = "0" * 64


def _ledger(case_id: str) -> Path:
    if not cases.is_open(case_id):
        raise core.ZroError(f"{case_id} is locked. Open it first: zro case open {case_id}")
    return cases.mount_point(case_id) / "evidence/ledger.jsonl"


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def entry_hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def entries(case_id: str) -> list[dict]:
    path = _ledger(case_id)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def add(case_id: str, source: Path, note: str, origin: str = "") -> dict:
    source = Path(source).expanduser()
    if not source.is_file():
        raise core.ZroError(f"{source} is not a file. Pack folders into an archive first.")
    known = entries(case_id)
    number = len(known) + 1
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", source.name).lstrip(".") or "file"
    target = _ledger(case_id).parent / f"{number:04d}-{safe}"
    if target.exists():
        raise core.ZroError(f"{target.name} already exists. Run 'zro evidence verify {case_id}' first.")
    before = file_hash(source)
    shutil.copyfile(source, target)
    after = file_hash(target)
    if before != after:
        target.unlink()
        raise core.ZroError("The copy does not match the original, so nothing was added.")
    os.chmod(target, 0o400)
    entry = {"number": number, "added": core.stamp(), "file": target.name, "sha256": after,
             "bytes": target.stat().st_size, "origin": origin or str(source), "note": note,
             "previous": known[-1]["hash"] if known else START}
    entry["hash"] = entry_hash(entry)
    with _ledger(case_id).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return entry


def verify(case_id: str, expected_head: str = "") -> dict:
    problems, previous = [], START
    known = entries(case_id)
    base = _ledger(case_id).parent
    for position, entry in enumerate(known, 1):
        label = f"Entry {position}"
        if entry.get("number") != position:
            problems.append(f"{label}: numbering is broken.")
        if entry.get("previous") != previous:
            problems.append(f"{label}: does not follow the entry before it.")
        if entry_hash(entry) != entry.get("hash"):
            problems.append(f"{label}: the record was edited.")
        path = base / Path(entry.get("file", "")).name
        if not path.is_file():
            problems.append(f"{label}: {path.name} is missing.")
        elif file_hash(path) != entry.get("sha256"):
            problems.append(f"{label}: {path.name} was changed.")
        previous = entry.get("hash", "")
    listed = {e.get("file") for e in known} | {"ledger.jsonl"}
    for path in sorted(base.iterdir()):
        if path.name not in listed:
            problems.append(f"{path.name} is in the folder but not in the ledger.")
    if expected_head and expected_head != previous:
        problems.append("The head hash does not match the one you supplied.")
    return {"entries": len(known), "head": previous if known else "", "problems": problems, "ok": not problems}
