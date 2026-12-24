"""Zro, the assistant. One lead that can start helpers, always behind the approval guard."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import threading
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

from . import budget, cases, core


def local_ready(config: dict) -> tuple[bool, str]:
    settings = config["assistant"]
    try:
        with urllib.request.urlopen(settings["local_url"] + "/api/tags", timeout=3) as reply:
            names = [m["name"] for m in json.load(reply).get("models", [])]
    except (OSError, ValueError):
        return False, "The local AI service is not running. Start it with: zro local start"
    if settings["local_model"] not in names:
        return False, f"{settings['local_model']} is not downloaded. Get it with: zro local pull"
    return True, ""


def choose_engine(config: dict, wanted: str = "", case_id: str = "") -> tuple[str, str]:
    """Return the engine and the reason, so the switch is never silent."""
    if case_id and not cases.load(case_id)["cloud_ai"]:
        return "local", "This client asked for no cloud AI."
    if (wanted or config["assistant"]["engine"]) == "local":
        return "local", ""
    if budget.summary(config)["over"]:
        return "local", "The monthly AI limit is reached, so Zro is using the local model."
    return "claude", ""


def environment(engine: str, config: dict, case_id: str, session: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ZRO_CASE", "ZRO_ENGINE", "ZRO_SESSION", "ZRO_SCREEN"))}
    env.update(ZRO_ENGINE="local" if engine == "local" else "cloud", ZRO_SESSION=session,
               ZRO_SCREEN="1" if config["assistant"]["screen_control"] else "0")
    if case_id:
        env["ZRO_CASE"] = case_id
    if engine == "local":
        env.update(ANTHROPIC_BASE_URL=config["assistant"]["local_url"], ANTHROPIC_AUTH_TOKEN="ollama", ANTHROPIC_API_KEY="",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    return env


def arguments(engine: str, config: dict, case_id: str) -> list[str]:
    base = core.SHARE / "assistant"
    args = ["claude", "--settings", str(base / "settings.json"), "--setting-sources", "", "--strict-mcp-config",
            "--append-system-prompt-file", str(base / "prompt.md"), "--plugin-dir", str(base / "plugin"), "--no-chrome"]
    servers = [str(base / f"mcp-{name}.json") for name, on in config["assistant"]["mcp"].items() if on and not case_id]
    if config["assistant"]["screen_control"]:
        servers.append(str(base / "mcp-screen.json"))
    if servers:
        args += ["--mcp-config", *servers]
    if engine == "local":
        # The local model must not reach out on its own, and web tools need a cloud service anyway.
        args += ["--model", config["assistant"]["local_model"], "--disallowedTools", "WebSearch,WebFetch"]
    elif config["assistant"]["model"]:
        args += ["--model", config["assistant"]["model"]]
    return args


def workdir(case_id: str) -> Path:
    if case_id:
        if not cases.is_open(case_id):
            raise core.ZroError(f"{case_id} is locked. Open it first: zro case open {case_id}")
        return cases.mount_point(case_id)
    core.WORK.mkdir(parents=True, exist_ok=True)
    return core.WORK


def prepare(config: dict, case_id: str = "", engine: str = "") -> tuple[str, str]:
    chosen, reason = choose_engine(config, engine, case_id)
    if not core.have("claude"):
        raise core.ZroError("Claude Code is not installed. Run: zro setup")
    if chosen == "local":
        ready, problem = local_ready(config)
        if not ready:
            raise core.ZroError(f"{reason} {problem}".strip())
    return chosen, reason


def interactive(config: dict, case_id: str = "", engine: str = "", prompt: str = "") -> None:
    chosen, reason = prepare(config, case_id, engine)
    if reason:
        print(reason)
    session = str(uuid.uuid4())
    os.chdir(workdir(case_id))
    args = arguments(chosen, config, case_id)
    os.execvpe("claude", args + (["--", prompt] if prompt else []), environment(chosen, config, case_id, session))


class Job:
    """One message to Zro. The Command Center reads its events while it runs."""

    def __init__(self, chat: str):
        self.id, self.chat = secrets.token_hex(8), chat
        self.events: list[dict] = []
        self.done = False
        self.changed = threading.Condition()
        self.process: subprocess.Popen | None = None

    def add(self, kind: str, **data) -> None:
        with self.changed:
            self.events.append({"kind": kind, **data})
            self.changed.notify_all()

    def finish(self) -> None:
        with self.changed:
            self.done = True
            self.changed.notify_all()

    def after(self, index: int, wait: float = 20) -> tuple[list[dict], bool]:
        with self.changed:
            if len(self.events) <= index and not self.done:
                self.changed.wait(wait)
            return self.events[index:], self.done

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()


def read_stream(lines, add: Callable[..., None]) -> dict:
    """Turn Claude Code's stream into simple events. Returns the final result entry."""
    final: dict = {}
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            add("session", id=event.get("session_id", ""), model=event.get("model", ""))
        elif event.get("type") == "assistant":
            helper = bool(event.get("parent_tool_use_id"))
            for block in event.get("message", {}).get("content", []):
                if block.get("type") == "text" and block["text"].strip() and not helper:
                    add("text", text=block["text"])
                elif block.get("type") == "tool_use":
                    data = block.get("input", {})
                    detail = data.get("description") or data.get("command") or data.get("file_path") or data.get("query") or ""
                    add("step", tool=block.get("name", ""), detail=str(detail)[:200], helper=helper)
        elif event.get("type") == "result":
            final = event
    return final


def send(job: Job, text: str, config: dict, case_id: str = "", resume: str = "", engine: str = "") -> None:
    """Runs in a thread. Every failure becomes a visible event."""
    try:
        chosen, reason = prepare(config, case_id, engine)
        if reason:
            job.add("notice", text=reason)
        args = arguments(chosen, config, case_id) + ["-p", "--output-format", "stream-json", "--verbose"]
        if resume:
            args += ["--resume", resume]
        job.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                       cwd=workdir(case_id), env=environment(chosen, config, case_id, job.chat))
        errors: list[str] = []
        reader = threading.Thread(target=lambda: errors.extend(job.process.stderr), daemon=True)
        reader.start()
        job.process.stdin.write(text)
        job.process.stdin.close()
        final = read_stream(job.process.stdout, job.add)
        job.process.wait()
        reader.join(2)
        if final.get("is_error") or not final:
            problem = final.get("result") or "".join(errors).strip()[-600:] or "Zro stopped before it finished."
            job.add("error", text=str(problem))
        charge(final, chosen, config)
    except (core.ZroError, OSError) as exc:
        job.add("error", text=str(exc))
    finally:
        job.finish()


def charge(final: dict, engine: str, config: dict) -> None:
    if engine != "local":
        budget.record("Zro", float(final.get("total_cost_usd") or 0), bool(os.environ.get("ANTHROPIC_API_KEY")))


def plain_text(prompt: str, config: dict) -> str:
    """Text in, text out. No tools, no settings, nothing saved."""
    engine, _ = prepare(config)
    args = ["claude", "-p", "--output-format", "json", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
            "--no-session-persistence", "--no-chrome"]
    if engine == "local":
        args += ["--model", config["assistant"]["local_model"]]
    result = core.run(args, stdin=prompt, env=environment(engine, config, "", ""), check=False, timeout=600)
    try:
        final = json.loads(result.stdout)
    except ValueError as exc:
        raise core.ZroError((result.stderr or "the AI did not answer").strip()[-300:]) from exc
    if isinstance(final, list):
        final = next((e for e in final if e.get("type") == "result"), {})
    charge(final, engine, config)
    if final.get("is_error"):
        raise core.ZroError(str(final.get("result", "the AI returned an error"))[:300])
    return str(final.get("result", ""))


def second_opinion(who: str, question: str) -> list[str]:
    """Ask ChatGPT (Codex) or Gemini (Antigravity) without giving either one write access."""
    if who == "chatgpt":
        return ["codex", "exec", "--sandbox", "read-only", "--skip-git-repo-check", question]
    if who == "gemini":
        return ["agy", "--sandbox", "-p", question]
    raise core.ZroError("Choose chatgpt or gemini.")
