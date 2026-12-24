"""Real restic backups. /dev/shm stands in for a second drive, because it is a different file system."""
import shutil
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def drive():
    folder = Path(tempfile.mkdtemp(prefix="zro-drive-", dir="/dev/shm"))
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def test_backup_restore_and_client_removal(zro, case, drive):
    zro.cases.create("other", "Other Client", "", [])
    zro.backup.setup("local", str(drive / "a"))
    zro.backup.setup("offsite", str(drive / "b"))
    config = zro.core.load_config()
    for _ in range(2):
        assert all(r["ok"] for r in zro.backup.run_backup(config).values()), zro.backup.run_backup(config)
    assert zro.backup.test_restore(config, "local")["matching"] >= 1
    assert b"plan" not in b"".join(p.read_bytes() for p in (drive / "a").rglob("*") if p.is_file())

    # The off-site drive is unplugged when the client is deleted. It is cleared when it comes back.
    (drive / "b").rename(drive / "b-away")
    assert zro.backup.run_backup(config)["offsite"]["message"] == "Drive not connected."
    zro.cases.close(case, 1)
    result = zro.retention.purge(case, case, config)
    assert result["backups_cleared"] == ["local"] and result["backups_waiting"] == ["offsite"]
    listing = lambda repo: zro.backup.restic(str(repo), "snapshots", "--json").stdout  # noqa: E731
    assert f"case-{case}" not in listing(drive / "a") and "case-other" in listing(drive / "a") and '"home"' in listing(drive / "a")
    (drive / "b-away").rename(drive / "b")
    assert f"case-{case}" in listing(drive / "b")
    assert zro.backup.run_backup(config)["offsite"]["ok"]
    assert f"case-{case}" not in listing(drive / "b") and zro.backup.queued() == []


def test_same_drive_is_refused(zro):
    with pytest.raises(zro.core.ZroError):
        zro.backup.setup("local", str(zro.home / "backup"))


def test_recovery_kit_brings_back_a_lost_keyring(zro, case, drive):
    zro.backup.setup("local", str(drive / "a"))
    zro.backup.run_backup(zro.core.load_config())
    keys = {name: zro.core.secret_get(name) for name in ("backup", f"case/{case}")}
    kit = zro.backup.export_kit(zro.tmp / "kit.gpg")
    assert keys["backup"].encode() not in kit.read_bytes()
    assert zro.backup.kit_state()["missing_cases"] == []
    for name in keys:
        zro.core.secret_delete(name)
    assert zro.core.secret_get("backup") is None
    zro.backup.import_kit(kit)
    assert {name: zro.core.secret_get(name) for name in keys} == keys
    zro.cases.create("later", "Later", "", [])
    assert zro.backup.kit_state()["missing_cases"] == ["later"]


def test_everything_comes_back_after_a_drive_failure(zro, case, drive):
    (zro.cases.mount_point(case) / "notes.txt").write_text("client notes\n")
    zro.backup.setup("local", str(drive / "a"))
    zro.backup.run_backup(zro.core.load_config())
    kit = zro.backup.export_kit(zro.tmp / "kit.gpg")
    zro.cases.lock(case)

    # A new drive: no files, no keys, no settings.
    for name in ("backup", f"case/{case}"):
        zro.core.secret_delete(name)
    shutil.rmtree(zro.home)
    zro.home.mkdir()
    zro.backup.import_kit(kit)
    zro.backup.setup("local", str(drive / "a"))
    folder = zro.home / "Restored"
    result = zro.backup.restore(zro.core.load_config(), "local", folder)
    assert result["cases"] == [case] and result["no_key"] == [] and result["kept"] == []
    plan, = folder.rglob("plan.txt")
    assert plan.read_text() == "plan\n"
    assert zro.cases.load(case)["client"] and not zro.cases.is_open(case)
    zro.cases.open_case(case)
    if not zro.stand_in:
        assert (zro.cases.mount_point(case) / "notes.txt").read_text() == "client notes\n"

    again = zro.backup.restore(zro.core.load_config(), "local", zro.home / "Second")
    assert again["kept"] == [case] and again["cases"] == []
    with pytest.raises(zro.core.ZroError):
        zro.backup.restore(zro.core.load_config(), "local", folder)
