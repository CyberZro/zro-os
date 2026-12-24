"""Runs the real Claude Code with Zro's settings. Only the model behind it is a stand-in."""
import json
import shutil
import threading
import time
from pathlib import Path

import pytest

GUARD = Path("/usr/libexec/zro/zro-guard")
pytestmark = pytest.mark.skipif(not shutil.which("claude") or not GUARD.exists(),
                                reason="needs Claude Code and tests/link.sh")


def ask(zro, text, answer=None, **extra):
    """Send one message. `answer` decides the approval if one appears."""
    job = zro.assistant.Job("a" * 32)
    thread = threading.Thread(target=zro.assistant.send, args=(job, text, zro.core.load_config()), kwargs=extra)
    thread.start()
    asked = []
    while thread.is_alive():
        for row in zro.approvals.pending():
            asked.append(row)
            zro.approvals.decide(row["id"], bool(answer), "test")
        time.sleep(0.2)
    return job, asked


def use(tool, **detail):
    return f"use {tool} {json.dumps(detail)}"


def texts(job, kind="text"):
    return " ".join(e.get("text", "") for e in job.events if e["kind"] == kind)


def test_a_plain_answer_and_a_follow_up(zro, ai):
    job, asked = ask(zro, "hello")
    assert texts(job) == "Hello from the test model." and not asked and not texts(job, "error"), job.events
    session = next(e["id"] for e in job.events if e["kind"] == "session")
    second, _ = ask(zro, "and again", resume=session)
    assert not texts(second, "error")
    assert "hello" in json.dumps(ai.seen[-1]["messages"]), "the follow-up lost the earlier message"
    assert zro.budget.summary(zro.core.load_config())["billed"] >= 0


def test_reading_is_free_and_secrets_are_not(zro, ai):
    _, asked = ask(zro, use("Read", file_path=str(zro.home / "Documents/plan.txt")))
    assert not asked and "plan" in ai.results[-1]["text"]
    ask(zro, use("Read", file_path=str(zro.home / ".ssh/id_ed25519")), answer=True)
    assert ai.results[-1]["error"] and "PRIVATE KEY" not in json.dumps(ai.seen)


def test_the_answer_is_obeyed(zro, ai):
    target = zro.home / "Zro/made.txt"
    _, asked = ask(zro, use("Bash", command=f"echo hi > {target}", description="make"), answer=False)
    assert len(asked) == 1 and ai.results[-1]["error"] and not target.exists()
    _, asked = ask(zro, use("Bash", command=f"echo hi > {target}", description="make"), answer=True)
    assert len(asked) == 1 and target.read_text() == "hi\n", ai.results[-1]


def test_a_broken_guard_blocks(zro, ai):
    zro.core.CONFIG.write_text("{ not json")
    config = {**zro.core.DEFAULTS, "assistant": {**zro.core.DEFAULTS["assistant"], "mcp": {}}}
    zro.core.load_config = lambda: config
    zro.assistant.core.load_config = lambda: config
    target = zro.home / "Zro/made.txt"
    job = zro.assistant.Job("b" * 32)
    zro.assistant.send(job, use("Bash", command=f"echo hi > {target}", description="make"), config)
    assert not target.exists() and ai.results[-1]["error"]


def test_zro_commands_work_inside_zro(zro, ai):
    job, asked = ask(zro, use("Bash", command="zro status", description="look"), answer=True)
    assert not ai.results[-1]["error"], ai.results[-1]["text"][:600]
    assert "VPN" in ai.results[-1]["text"]


def test_helpers_are_guarded_too(zro, ai):
    target = zro.home / "Zro/helper.txt"
    inner = use("Bash", command=f"echo hi > {target}", description="make")
    job, asked = ask(zro, use("Agent", description="help", prompt=inner, subagent_type="zro:coder", run_in_background=False), answer=False)
    assert any("helper.txt" in r["detail"] for r in asked), (asked, ai.results)
    assert not target.exists()


def test_a_no_cloud_client_stays_local(zro, ai, case):
    zro.cases.cloud_off(case)
    job, _ = ask(zro, "hello", case_id=case, engine="claude")
    assert "no cloud AI" in texts(job, "notice") and not texts(job, "error"), job.events
    assert {r["model"] for r in ai.seen} == {zro.core.load_config()["assistant"]["local_model"]}
    # A normal cloud chat must not be able to read that client's files.
    secret = zro.cases.mount_point(case) / "notes/secret.md"
    secret.write_text("CLIENT SECRET")
    ask(zro, use("Read", file_path=str(secret)), answer=True)
    assert "CLIENT SECRET" not in json.dumps(ai.seen)
    ask(zro, use("Bash", command=f"cat {secret}", description="x"), answer=True)
    assert "CLIENT SECRET" not in json.dumps(ai.seen)


def test_the_limit_switches_to_local(zro, ai):
    zro.budget.record("test", 301, True)
    job, _ = ask(zro, "hello")
    assert "limit is reached" in texts(job, "notice")
    assert ai.seen[-1]["model"] == zro.core.load_config()["assistant"]["local_model"]


def test_text_only_calls_have_no_tools(zro, ai):
    assert zro.assistant.plain_text("summarise", zro.core.load_config()) == "Hello from the test model."
    assert not ai.seen[-1].get("tools")


def test_problems_are_shown(zro, ai):
    ai.models = []
    job, _ = ask(zro, "hello", engine="local")
    assert "not downloaded" in texts(job, "error") and job.done
    job, _ = ask(zro, "hello", case_id="nothere")
    assert texts(job, "error")
