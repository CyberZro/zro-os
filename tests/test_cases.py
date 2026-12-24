import json
from datetime import timedelta
from pathlib import Path

import pytest


def test_life_of_a_case(zro, case):
    root = zro.cases.mount_point(case)
    assert sorted(p.name for p in root.iterdir()) == ["evidence", "notes", "output", "reports"]
    (root / "notes/a.md").write_text("private words")
    zro.cases.lock(case)
    assert not zro.cases.is_open(case) and not root.exists()
    zro.cases.open_case(case)
    assert (root / "notes/a.md").read_text() == "private words"
    record = zro.cases.close(case, 90)
    left = zro.core.parse_stamp(record["delete_after"]) - zro.core.now()
    assert timedelta(days=89, hours=23) < left <= timedelta(days=90)
    assert zro.cases.reopen(case)["delete_after"] is None


def test_the_vault_really_encrypts(zro, case):
    vault = zro.cases.cipher_dir(case)
    assert (vault / "gocryptfs.conf").is_file()
    key = zro.core.secret_get(zro.cases.key_name(case))
    assert len(key) >= 48 and all(key.encode() not in p.read_bytes() for p in vault.rglob("*") if p.is_file())


def test_bad_names_and_missing_details(zro, case):
    for name in ("../x", "UPPER", "a b", "", "x" * 60, "-x"):
        with pytest.raises(zro.core.ZroError):
            zro.cases.create(name, "c", "", [])
    with pytest.raises(zro.core.ZroError):
        zro.cases.create(case, "again", "", [])
    zro.cases.create("noauth", "Client", "", [])
    with pytest.raises(zro.core.ZroError):
        zro.cases.add_scope("noauth", "example.com")
    for target in ("*", "http://example.com/x", "10.0.0.0/99", "999.1.1.1", "a;b"):
        with pytest.raises(zro.core.ZroError):
            zro.cases.add_scope(case, target)


def test_a_failed_create_leaves_nothing(zro, monkeypatch):
    monkeypatch.setattr(zro.cases, "open_case", lambda _: (_ for _ in ()).throw(zro.core.ZroError("no")))
    with pytest.raises(zro.core.ZroError):
        zro.cases.create("broken", "Client", "", [])
    assert not zro.cases.folder("broken").exists() and zro.core.secret_get("case/broken") is None


def test_files_left_in_a_locked_folder_stop_the_unlock(zro, case):
    zro.cases.lock(case)
    root = zro.cases.mount_point(case)
    root.mkdir(parents=True)
    (root / "stray.txt").write_text("x")
    with pytest.raises(zro.core.ZroError):
        zro.cases.open_case(case)


def test_cloud_off_deletes_only_this_cases_chats(zro, case):
    zro.cases.create("acme-10", "Other", "", [])
    store = zro.home / ".claude/projects"
    dash = lambda name: str(zro.cases.mount_point(name)).replace("/", "-").replace(".", "-").replace("_", "-")  # noqa: E731
    for name in (dash(case), dash(case) + "-notes", dash("acme-10"), "-somewhere-else"):
        (store / name).mkdir(parents=True)
    result = zro.cases.cloud_off(case)
    assert result["local_transcripts_deleted"] == 2
    assert sorted(p.name for p in store.iterdir()) == sorted([dash("acme-10"), "-somewhere-else"])
    assert zro.assistant.choose_engine(zro.core.load_config(), "claude", case)[0] == "local"


def test_evidence_ledger(zro, case):
    source = zro.tmp / "capture file.txt"
    source.write_text("one")
    first = zro.evidence.add(case, source, "first")
    source.write_text("two")
    zro.evidence.add(case, source, "second")
    good = zro.evidence.verify(case)
    assert good["ok"] and good["entries"] == 2
    folder = zro.cases.mount_point(case) / "evidence"
    assert (folder / first["file"]).read_text() == "one"

    (folder / first["file"]).chmod(0o600)
    (folder / first["file"]).write_text("ONE")
    assert "was changed" in zro.evidence.verify(case)["problems"][0]
    (folder / first["file"]).write_text("one")

    ledger = folder / "ledger.jsonl"
    original = ledger.read_text()
    ledger.write_text(original.replace('"first"', '"edited"'))
    assert not zro.evidence.verify(case)["ok"]
    ledger.write_text(original.splitlines()[1] + "\n")
    assert not zro.evidence.verify(case)["ok"]
    ledger.write_text(original.splitlines()[0] + "\n")
    assert not zro.evidence.verify(case, good["head"])["ok"]       # cut short, caught by the head hash
    ledger.write_text(original)
    (folder / "extra.txt").write_text("x")
    assert "not in the ledger" in zro.evidence.verify(case)["problems"][0]


def test_reports_build_in_every_style(zro, case):
    import pytest as _pytest
    _pytest.importorskip("weasyprint")
    for style in zro.report.STYLES:
        made = zro.report.build_file(zro.core.SHARE / "reports/sample.json", zro.tmp / f"{style}.pdf", style)
        assert Path(made).read_bytes()[:5] == b"%PDF-"


def test_retention_needs_the_name_and_removes_everything(zro, case):
    config = zro.core.load_config()
    with pytest.raises(zro.core.ZroError):
        zro.retention.purge(case, case, config)                      # still active
    zro.cases.close(case, 90)
    assert zro.retention.review(config) == {"warn": [], "due": []}
    record = zro.cases.load(case)
    record["delete_after"] = zro.core.stamp(zro.core.now() + timedelta(days=3))
    zro.cases.save(record)
    assert zro.retention.review(config)["warn"][0]["days_left"] == 3
    record["delete_after"] = zro.core.stamp(zro.core.now() - timedelta(days=1))
    zro.cases.save(record)
    assert zro.retention.review(config)["due"][0]["id"] == case
    with pytest.raises(zro.core.ZroError):
        zro.retention.purge(case, "acme", config)
    zro.retention.purge(case, case, config)
    assert not zro.cases.folder(case).exists() and zro.core.secret_get(f"case/{case}") is None
    assert json.loads((zro.core.DATA / "deletions.json").read_text())[0]["case"] == case
