import json
import subprocess
import threading
import time

import pytest


def file(zro, level="ask", detail=None, session="s1", minutes=5, tool="Bash"):
    return zro.approvals.create(tool, detail or {"command": "touch x"}, "Run a command: touch x", "why", level, "/tmp", "", session, minutes)


def test_yes_no_and_silence(zro):
    a, b, c = file(zro), file(zro), file(zro, minutes=-1)
    zro.approvals.decide(a["id"], True, "command center")
    zro.approvals.decide(b["id"], False, "command center")
    assert zro.approvals.wait(a)[0] is True
    assert zro.approvals.wait(b) == (False, "The user said no.")
    assert zro.approvals.wait(c) == (False, "Nobody answered in time.")
    with pytest.raises(zro.core.ZroError):
        zro.approvals.decide(b["id"], True, "command center")


def test_session_approval_covers_only_the_same_command(zro):
    row = file(zro)
    zro.approvals.decide(row["id"], True, "command center", for_session=True)
    assert zro.approvals.allowed_for_session("s1", "Bash", {"command": "touch x"})
    assert not zro.approvals.allowed_for_session("s1", "Bash", {"command": "touch y"})
    assert not zro.approvals.allowed_for_session("s2", "Bash", {"command": "touch x"})


def test_password_approval(zro, password):
    row = file(zro, "strong")
    zro.approvals.decide(row["id"], True, "command center")
    assert zro.approvals.wait(row)[0] is True
    assert "touch x" in (password / "pkexec.log").read_text()
    subprocess.run(["sudo", "rm", str(zro.approvals.grant_path(row["id"]))], check=True)


def test_cancelled_password_leaves_it_waiting(zro, password):
    (password / "cancel").touch()
    row = file(zro, "strong")
    with pytest.raises(zro.core.ZroError):
        zro.approvals.decide(row["id"], True, "command center")
    assert zro.approvals.get(row["id"])["status"] == "pending"


def test_forged_approval_is_refused(zro):
    """Something running as the user edits the database directly. Without root's grant it still counts as no."""
    row = file(zro, "strong")
    with zro.approvals.connect() as db:
        db.execute("UPDATE approvals SET status='approved', method='forged' WHERE id=?", (row["id"],))
    assert zro.approvals.wait(row) == (False, "The password check could not be verified.")


def test_phone_cannot_approve_a_password_request(zro):
    with pytest.raises(zro.core.ZroError):
        zro.approvals.decide(file(zro, "strong")["id"], True, "phone")


def test_phone_codes_work_once(zro, monkeypatch):
    sent = []
    monkeypatch.setattr(zro.phone.urllib.request, "urlopen", lambda request, timeout: sent.append(json.loads(request.data)))
    config = zro.core.load_config()
    zro.phone.enable(config)
    row = file(zro)
    zro.phone.offer(row, config)
    yes = sent[0]["actions"][0]["body"]
    assert not zro.phone.accept("guess")
    assert zro.phone.accept(yes)
    assert zro.approvals.get(row["id"])["status"] == "approved"
    assert not zro.phone.accept(yes)


def test_guard_waits_then_answers(zro, monkeypatch):
    monkeypatch.setenv("ZRO_SESSION", "live")
    answer = {}
    event = {"tool_name": "Bash", "tool_input": {"command": "touch x"}, "cwd": str(zro.home / "Zro")}
    thread = threading.Thread(target=lambda: answer.update(result=zro.guard.decide(event)))
    thread.start()
    for _ in range(50):
        if zro.approvals.pending():
            break
        time.sleep(0.05)
    assert "result" not in answer
    zro.approvals.decide(zro.approvals.pending()[0]["id"], True, "command center", for_session=True)
    thread.join(5)
    assert answer["result"][0] is True
    assert zro.guard.decide(event) == (True, "Already approved for this session.")


@pytest.mark.parametrize("text", ["", "nonsense", "[]", "{}", '{"tool_name": "Bash", "tool_input": "x"}'])
def test_guard_fails_closed(zro, text):
    result = subprocess.run(["/usr/libexec/zro/zro-guard"], input=text, text=True, capture_output=True)
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_guard_fails_closed_on_broken_settings(zro):
    zro.core.CONFIG.parent.mkdir(parents=True)
    zro.core.CONFIG.write_text("{broken")
    event = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "x"}, "cwd": "/tmp"})
    result = subprocess.run(["/usr/libexec/zro/zro-guard"], input=event, text=True, capture_output=True)
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
