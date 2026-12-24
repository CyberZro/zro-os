import http.client
import json
import threading
from http.server import ThreadingHTTPServer

import pytest


class Client:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def call(self, method, path, body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        base = {"Cookie": self.cookie, "Origin": f"http://127.0.0.1:{self.port}", "X-Zro": "1"}
        base.update({k.replace("_", "-"): v for k, v in headers.items()})
        base = {k: v for k, v in base.items() if v}
        link.request(method, path, json.dumps(body) if body is not None else None, base)
        reply = link.getresponse()
        data = reply.read()
        link.close()
        return reply, data

    def json(self, method, path, body=None, **headers):
        reply, data = self.call(method, path, body, **headers)
        return reply.status, json.loads(data)


@pytest.fixture
def web(zro, monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), zro.server.Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(zro.server, "open_terminal", lambda args: web_opened.append(args))
    web_opened.clear()
    client = Client(server.server_port)
    _, data = client.json("POST", "/login-code", Authorization=f"Bearer {zro.server.token()}")
    reply, _ = client.call("GET", f"/open?code={data['code']}")
    assert reply.status == 303
    cookie = reply.getheader("Set-Cookie")
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    client.cookie, client.code = cookie.split(";")[0], data["code"]
    yield client
    server.shutdown()


web_opened: list = []


def test_only_this_pc_and_this_page(zro, web):
    assert web.call("GET", f"/open?code={web.code}")[0].status == 403                  # codes work once
    assert web.call("POST", "/login-code", Authorization="Bearer wrong")[0].status == 403
    assert web.call("GET", "/", Host="evil.example")[0].status == 403                   # DNS rebinding
    assert web.call("GET", "/", Host=f"localhost:{web.port}")[0].status == 403
    assert web.call("GET", "/api/status", Cookie="zro=guess")[0].status == 401
    for bad in ({"Origin": "https://evil.example"}, {"Origin": ""}, {"X_Zro": ""}, {"Cookie": ""}):
        assert web.call("POST", "/api/settings", {}, **bad)[0].status == 403
    for path in ("/../server.py", "/%2e%2e/apps/apps.json", "/../../../../etc/passwd", "/nothing"):
        assert web.call("GET", path)[0].status == 404
    reply, _ = web.call("GET", "/")
    assert reply.status == 200 and "default-src 'none'" in reply.getheader("Content-Security-Policy")


def test_every_read_works(zro, web, case):
    for name in zro.server.GETS:
        if name != "events":
            status, data = web.json("GET", f"/api/{name}")
            assert status == 200, (name, data)
    assert web.json("GET", "/api/events?job=none")[0] == 409 and web.json("GET", "/api/none")[0] == 404


def test_settings_have_limits(zro, web):
    ok = web.json("POST", "/api/settings", {"budget": {"monthly_limit_usd": 250, "subscriptions": [{"name": "Claude", "monthly_usd": 20}]},
                                            "assistant": {"screen_control": True}})
    assert ok[0] == 200 and ok[1]["budget"]["monthly_limit_usd"] == 250
    for bad in ({"retention": {"days": 0}}, {"retention": {"days": "90"}}, {"assistant": {"engine": "other"}},
                {"assistant": {"routine_tools": ["Bash"]}}, {"assistant": {"local_url": "http://evil"}}, {"phone": {"server": "x"}},
                {"budget": {"monthly_limit_usd": True}}, {"budget": 5}, {"center": {"port": 1}}):
        assert web.json("POST", "/api/settings", bad)[0] in (400, 409), bad
    assert zro.core.load_config()["retention"]["days"] == 90


def test_terminal_actions_are_a_fixed_list(zro, web, case):
    assert web.json("POST", "/api/terminal", {"action": "backup-run"})[0] == 200
    assert web.json("POST", "/api/terminal", {"action": "tool-run", "target": "web", "case": case})[0] == 200
    assert web_opened == [["backup", "run"], ["tool", "run", "web", "--case", case]]
    for bad in ({"action": "rm"}, {"action": "tool-run", "target": "web; id"}, {"action": "case-ask", "target": "../x"},
                {"action": "app-install", "target": "--help"}, {"action": "distro", "target": "x"}):
        assert web.json("POST", "/api/terminal", bad)[0] in (400, 409), bad
    assert len(web_opened) == 2


def test_cases_and_approvals_through_the_page(zro, web):
    status, _ = web.json("POST", "/api/case", {"action": "create", "id": "web-1", "client": "Client", "authorization": "SOW",
                                               "scope": "a.example.com, 10.0.0.0/24"})
    assert status == 200 and zro.cases.load("web-1")["scope"] == ["a.example.com", "10.0.0.0/24"]
    for action in ("lock", "open", "close", "reopen", "cloud-off"):
        status, data = web.json("POST", "/api/case", {"action": action, "id": "web-1"})
        assert status == 200, (action, data)
    row = zro.approvals.create("Bash", {"command": "ls"}, "Run ls", "why", "ask", "/", "", "s", 5)
    assert web.json("GET", "/api/approvals")[1]["pending"][0]["detail"] == {"command": "ls"}
    assert web.json("POST", "/api/decide", {"id": row["id"], "approve": "yes"})[1]["status"] == "denied"  # only true means yes
    assert web.json("POST", "/api/decide", {"id": row["id"], "approve": True})[0] == 409


def test_password_requests_need_the_password(zro, web, password):
    row = zro.approvals.create("Bash", {"command": "sudo x"}, "Run as admin", "why", "strong", "/", "", "s", 5)
    (password / "cancel").touch()
    assert web.json("POST", "/api/decide", {"id": row["id"], "approve": True})[0] == 409
    assert zro.approvals.get(row["id"])["status"] == "pending"
    (password / "cancel").unlink()
    assert web.json("POST", "/api/decide", {"id": row["id"], "approve": True})[1]["status"] == "approved"


def test_chat_streams_events(zro, web, ai):
    import shutil
    if not shutil.which("claude"):
        pytest.skip("needs Claude Code")
    _, started = web.json("POST", "/api/chat", {"text": "hello"})
    seen, done = [], False
    while not done:
        _, data = web.json("GET", f"/api/events?job={started['job']}&after={len(seen)}")
        seen, done = seen + data["events"], data["done"]
    assert [e["text"] for e in seen if e["kind"] == "text"] == ["Hello from the test model."]
    assert web.json("POST", "/api/chat", {"text": "  "})[0] == 409
    assert web.json("POST", "/api/chat", {"text": "x", "resume": "--help"})[0] == 409
