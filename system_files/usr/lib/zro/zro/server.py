"""Command Center: a small web page served only to this PC.

Three locks: it listens on 127.0.0.1, it needs a session cookie that only 'zro center' can create,
and every change must come from its own page (Host, Origin and a custom header are checked).
"""
from __future__ import annotations

import json
import mimetypes
import secrets
import subprocess
import threading
import time
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import approvals, apps, assistant, backup, brief, cases, core, phone, retention, status, tools

PAGE = core.SHARE / "command-center"
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; "
          "form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
SESSIONS: dict[str, float] = {}
CODES: dict[str, float] = {}
JOBS: dict[str, assistant.Job] = {}
LOCK = threading.Lock()
LIFETIME = 12 * 3600

# The page can only start these commands. It never sends a command line of its own.
TERMINAL = {
    "setup": ["setup"], "ask": ["ask"], "ask-local": ["ask", "--local"], "backup-setup": ["backup", "setup"],
    "backup-run": ["backup", "run"], "backup-test": ["backup", "test"], "backup-restore": ["backup", "restore"],
    "vpn-on": ["vpn", "on"], "vpn-import": ["vpn", "import"], "local-start": ["local", "start"], "local-pull": ["local", "pull"], "doctor": ["doctor"], "keys-export": ["keys", "export"],
}
TERMINAL_CASE = {"case-ask": ["ask", "--case"], "case-purge": ["case", "purge"], "case-report": ["report", "build"]}


def token() -> str:
    path = core.CONTROL / "center.token"
    if not path.exists():
        core.private_dir(core.CONTROL)
        core.write_private(path, secrets.token_urlsafe(48))
    return path.read_text(encoding="utf-8").strip()


def open_terminal(args: list[str]) -> None:
    command = ["konsole", "--hold", "-e", "/usr/bin/zro", *args]
    try:
        subprocess.Popen(command, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise core.ZroError("Konsole is not installed.") from exc


# --- reads ---------------------------------------------------------------------------------------

def get_status(_):
    return status.everything(core.load_config())


def get_approvals(_):
    keep = ("id", "created", "expires", "level", "tool", "summary", "reason", "case_id", "status", "decided", "method")
    shown = []
    for row in approvals.pending():
        shown.append({**{k: row[k] for k in keep}, "detail": json.loads(row["detail"])["input"]})
    return {"pending": shown, "history": [{k: r[k] for k in keep} for r in approvals.history(40)]}


def get_cases(_):
    return {"cases": [{**c, "open": cases.is_open(c["id"])} for c in cases.all_cases()]}


def get_brief(_):
    return {"report": brief.latest()}


def get_apps(_):
    return {"apps": status.app_list()}


def get_tools(_):
    return {"boxes": [{"id": n, "name": b[0], "installed": tools.installed(n)} for n, b in tools.BOXES.items()],
            "systems": list(tools.DISTROS), "open_cases": [c["id"] for c in cases.all_cases() if cases.is_open(c["id"])]}


def get_backups(_):
    config = core.load_config()
    return {"targets": config["backup"]["targets"], "last": backup.last_runs(), "kit": backup.kit_state(),
            "waiting": backup.queued()}


def get_settings(_):
    config = core.load_config()
    return {k: config[k] for k in ("assistant", "budget", "brief", "retention", "phone")}


def get_events(query):
    job = JOBS.get(query.get("job", ""))
    if not job:
        raise core.ZroError("That conversation is no longer running.")
    events, done = job.after(max(0, int(query.get("after", "0"))))
    return {"events": events, "done": done}


# --- changes -------------------------------------------------------------------------------------

def post_decide(body):
    row = approvals.decide(str(body["id"]), body["approve"] is True, "command center", body.get("for_session") is True)
    return {"status": row["status"]}


def post_chat(body):
    text = str(body.get("text", "")).strip()
    if not text:
        raise core.ZroError("Type a message first.")
    if len(text) > 100_000:
        raise core.ZroError("That message is too long. Save it as a file in ~/Zro and ask Zro to read it.")
    chat = str(body.get("chat", ""))
    job = assistant.Job(chat if len(chat) == 32 and chat.isalnum() else secrets.token_hex(16))
    with LOCK:
        for old in [k for k, j in JOBS.items() if j.done][:-20]:
            del JOBS[old]
        if any(j.chat == job.chat and not j.done for j in JOBS.values()):
            raise core.ZroError("Zro is still working on your last message.")
        JOBS[job.id] = job
    resume = str(body.get("resume", ""))
    if resume and not all(c in "0123456789abcdef-" for c in resume):
        raise core.ZroError("That conversation ID is not valid.")
    threading.Thread(target=assistant.send, daemon=True, args=(
        job, text, core.load_config(), str(body.get("case", "")), resume, "local" if body.get("local") is True else "")).start()
    return {"job": job.id, "chat": job.chat}


def post_stop(body):
    job = JOBS.get(str(body.get("job", "")))
    if job:
        job.stop()
    return {}


def post_case(body):
    case_id, action = str(body.get("id", "")), body.get("action")
    if action == "create":
        return cases.create(case_id, str(body.get("client", "")), str(body.get("authorization", "")),
                            [s for s in str(body.get("scope", "")).replace(",", " ").split() if s])
    if action == "open":
        return {"path": str(cases.open_case(case_id))}
    if action == "lock":
        cases.lock(case_id)
        return {}
    if action == "close":
        return cases.close(case_id, int(core.load_config()["retention"]["days"]))
    if action == "reopen":
        return cases.reopen(case_id)
    if action == "cloud-off":
        return cases.cloud_off(case_id)
    raise core.ZroError("Unknown case action.")


def post_terminal(body):
    action, target = str(body.get("action", "")), str(body.get("target", ""))
    if action in TERMINAL:
        open_terminal(TERMINAL[action])
    elif action in TERMINAL_CASE:
        cases.load(target)
        open_terminal([*TERMINAL_CASE[action], target])
    elif action in {"tool-build", "tool-run"} and target in tools.BOXES:
        case_id = str(body.get("case", ""))
        if case_id:
            cases.load(case_id)
        open_terminal(["tool", "build" if action == "tool-build" else "run", target, *(["--case", case_id] if case_id else [])])
    elif action == "distro" and target in tools.DISTROS:
        open_terminal(["tool", "system", target])
    elif action in {"app-install", "app-remove"}:
        apps.find(target)
        open_terminal(["app", action.split("-")[1], target])
    else:
        raise core.ZroError("Unknown action.")
    return {}


def post_brief(_):
    return {"report": brief.run(core.load_config())}


def post_settings(body):
    """Only these settings, only in these ranges."""
    config = core.load_config()

    def flag(value):
        if not isinstance(value, bool):
            raise core.ZroError("That setting is either on or off.")
        return value

    def number(low, high):
        def check(value):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise core.ZroError(f"Enter a number from {low} to {high}.")
            return value
        return check
    allowed = {
        ("assistant", "engine"): lambda v: v if v in {"claude", "local"} else flag(None),
        ("assistant", "screen_control"): flag, ("brief", "ai_summary"): flag,
        ("budget", "monthly_limit_usd"): number(0, 100000), ("retention", "days"): number(1, 3650),
    }
    for section, values in body.items():
        for key, value in values.items():
            if section == "budget" and key == "subscriptions":
                known = {p["name"]: p for p in config["budget"]["subscriptions"]}
                for plan in value:
                    if plan.get("name") in known:
                        price = plan.get("monthly_usd")
                        known[plan["name"]]["monthly_usd"] = None if price is None else number(0, 10000)(price)
            elif (section, key) in allowed:
                config[section][key] = allowed[(section, key)](value)
            else:
                raise core.ZroError(f"{section}.{key} cannot be changed here.")
    core.save_config(config)
    return get_settings(None)


GETS = {"status": get_status, "approvals": get_approvals, "cases": get_cases, "brief": get_brief, "apps": get_apps,
        "tools": get_tools, "backups": get_backups, "settings": get_settings, "events": get_events}
POSTS = {"decide": post_decide, "chat": post_chat, "stop": post_stop, "case": post_case, "terminal": post_terminal,
         "brief": post_brief, "settings": post_settings}


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "zro", "", "HTTP/1.1"
    timeout = 60

    def log_message(self, *_):
        pass

    def reply(self, code: int, body: bytes = b"", kind: str = "application/json", extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, code: int, value) -> None:
        self.reply(code, json.dumps(value).encode())

    def host_ok(self) -> bool:
        # Stops other websites from reaching this page through a DNS trick.
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def signed_in(self) -> bool:
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("zro")
        if not cookie:
            return False
        with LOCK:
            return SESSIONS.get(cookie.value, 0) > time.time()

    def body(self) -> dict:
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 <= size <= 1_000_000:
            raise core.ZroError("That request is too large.")
        value = json.loads(self.rfile.read(size) or b"{}")
        if not isinstance(value, dict):
            raise core.ZroError("Unexpected request.")
        return value

    def do_GET(self) -> None:
        if not self.host_ok():
            return self.reply(403)
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        if url.path == "/open":
            with LOCK:
                good = CODES.pop(query.get("code", ""), 0) > time.time()
            if not good:
                return self.page("signed-out.html", 403)
            session = secrets.token_urlsafe(32)
            with LOCK:
                SESSIONS[session] = time.time() + LIFETIME
            return self.reply(303, extra={"Location": "/", "Set-Cookie":
                                          f"zro={session}; HttpOnly; SameSite=Strict; Path=/; Max-Age={LIFETIME}"})
        if url.path.startswith("/api/"):
            if not self.signed_in():
                return self.json(401, {"error": "Open the Command Center again from the app menu."})
            return self.answer(GETS.get(url.path[5:]), query)
        if url.path == "/" and not self.signed_in():
            return self.page("signed-out.html", 403)
        return self.page("index.html" if url.path == "/" else url.path.lstrip("/"))

    def do_POST(self) -> None:
        if not self.host_ok():
            return self.reply(403)
        if self.path == "/login-code":
            given = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if not secrets.compare_digest(given.encode(), token().encode()):
                return self.reply(403)
            code = secrets.token_urlsafe(24)
            with LOCK:
                CODES[code] = time.time() + 60
            return self.json(200, {"code": code})
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if not self.signed_in() or self.headers.get("Origin") != origin or self.headers.get("X-Zro") != "1":
            self.close_connection = True
            return self.json(403, {"error": "Open the Command Center again from the app menu."})
        try:
            body = self.body()
        except (ValueError, core.ZroError) as exc:
            self.close_connection = True
            return self.json(400, {"error": str(exc)})
        return self.answer(POSTS.get(self.path.removeprefix("/api/")), body)

    def answer(self, action, value) -> None:
        if not action:
            return self.json(404, {"error": "Not found."})
        try:
            return self.json(200, action(value))
        except core.ZroError as exc:
            return self.json(409, {"error": str(exc)})
        except (KeyError, TypeError, ValueError, AttributeError):
            return self.json(400, {"error": "That request was not understood."})

    def page(self, name: str, code: int = 200) -> None:
        path = (PAGE / name).resolve()
        if not path.is_relative_to(PAGE.resolve()) or not path.is_file():
            return self.reply(404)
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.reply(code, path.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))


def serve() -> None:
    port = int(core.load_config()["center"]["port"])
    token()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    stop = threading.Event()
    threading.Thread(target=phone.listen, args=(stop,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()


def login_url() -> str:
    import urllib.request
    port = int(core.load_config()["center"]["port"])
    request = urllib.request.Request(f"http://127.0.0.1:{port}/login-code", method="POST", data=b"",
                                     headers={"Authorization": f"Bearer {token()}"})
    for attempt in range(20):
        try:
            with urllib.request.urlopen(request, timeout=5) as reply:
                return f"http://127.0.0.1:{port}/open?code={json.load(reply)['code']}"
        except OSError as exc:
            if attempt == 19:
                raise core.ZroError("The Command Center is not running. Try: systemctl --user restart zro-center") from exc
            time.sleep(0.25)
    raise AssertionError("unreachable")
