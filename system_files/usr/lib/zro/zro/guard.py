"""PreToolUse hook. Claude Code runs this before every tool call, including those of subagents.

Any crash here blocks the action: the hook is registered with "onFailure": "block" and this file
also turns every exception into a denial.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import approvals, cases, core, phone, policy


def context(cwd: str, config: dict) -> policy.Context:
    case_id = os.environ.get("ZRO_CASE", "")
    record = cases.load(case_id) if case_id else None
    return policy.Context(
        cwd=Path(os.path.realpath(cwd or os.getcwd())),
        case_id=case_id,
        case_root=cases.mount_point(case_id) if case_id else None,
        scope=tuple(record["scope"]) if record else (),
        cloud=os.environ.get("ZRO_ENGINE", "cloud") != "local",
        screen=os.environ.get("ZRO_SCREEN") == "1" or bool(config["assistant"]["screen_control"]),
        routine_tools=tuple(config["assistant"]["routine_tools"]),
        local_only_cases=tuple(cases.mount_point(c["id"]) for c in cases.all_cases() if not c["cloud_ai"]),
    )


def decide(event: dict) -> tuple[bool, str]:
    tool, detail = event.get("tool_name", ""), event.get("tool_input") or {}
    if not tool or not isinstance(detail, dict):
        return False, "The request was not in the expected form."
    config = core.load_config()
    ctx = context(event.get("cwd", ""), config)
    verdict = policy.judge(tool, detail, ctx)
    if verdict.level == policy.ALLOW:
        return True, verdict.reason
    if verdict.level == policy.DENY:
        return False, verdict.reason
    session = os.environ.get("ZRO_SESSION") or event.get("session_id", "")
    if verdict.level == policy.ASK and approvals.allowed_for_session(session, tool, detail):
        return True, "Already approved for this session."
    row = approvals.create(tool, detail, verdict.summary, verdict.reason, verdict.level, str(ctx.cwd), ctx.case_id,
                           session, int(config["assistant"]["approval_wait_minutes"]))
    core.notify("Zro needs a decision", verdict.summary if not ctx.case_id else f"Case {ctx.case_id}: open Approvals.",
                urgent=True)
    if verdict.level == policy.ASK and not ctx.case_id:
        phone.offer(row, config)
    return approvals.wait(row)


def main() -> int:
    try:
        allowed, reason = decide(json.load(sys.stdin))
    except Exception as exc:  # a broken guard must never mean "yes"
        allowed, reason = False, f"The approval guard failed, so this was blocked: {exc}"
    json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                      "permissionDecision": "allow" if allowed else "deny",
                                      "permissionDecisionReason": reason}}, sys.stdout)
    return 0
