"""A stand-in for the Anthropic API, so tests can run the real Claude Code without an account.

The last user message decides the answer. "use TOOL {json}" makes the model call that tool. Anything else gets text.
Every request is recorded, so tests can check what would have left the PC.
"""
from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        body = json.dumps({"models": self.server.models, "data": []}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if "count_tokens" in self.path:
            return self.plain({"input_tokens": 10})
        if "messages" not in self.path:
            return self.plain({})
        self.server.seen.append(request)
        blocks = self.answer(request)
        stop = "tool_use" if blocks[-1]["type"] == "tool_use" else "end_turn"
        message = {"id": f"msg_{len(self.server.seen)}", "type": "message", "role": "assistant", "model": request.get("model", ""),
                   "content": blocks, "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5}}
        if not request.get("stream"):
            return self.plain(message)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.event("message_start", {"message": {**message, "content": [], "stop_reason": None}})
        for index, block in enumerate(blocks):
            if block["type"] == "text":
                self.event("content_block_start", {"index": index, "content_block": {"type": "text", "text": ""}})
                self.event("content_block_delta", {"index": index, "delta": {"type": "text_delta", "text": block["text"]}})
            else:
                self.event("content_block_start", {"index": index, "content_block": {**block, "input": {}}})
                self.event("content_block_delta", {"index": index, "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}})
            self.event("content_block_stop", {"index": index})
        self.event("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 5}})
        self.event("message_stop", {})

    def answer(self, request):
        last = [m for m in request["messages"] if m["role"] == "user"][-1]["content"]
        blocks = [{"type": "text", "text": last}] if isinstance(last, str) else last
        for block in blocks:
            if block.get("type") == "tool_result":
                content = block.get("content")
                text = content if isinstance(content, str) else " ".join(b.get("text", "") for b in content or [])
                self.server.results.append({"error": bool(block.get("is_error")), "text": text})
                return [{"type": "text", "text": self.server.after or "The tool answered: " + text[:400]}]
        text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        found = re.search(r"^use (\w+) (\{.*\})$", text, re.M)
        if found and request.get("tools"):
            return [{"type": "text", "text": "I will do that now."},
                    {"type": "tool_use", "id": f"toolu_{len(self.server.seen)}", "name": found[1], "input": json.loads(found[2])}]
        return [{"type": "text", "text": self.server.reply}]

    def plain(self, value):
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def event(self, kind, data):
        self.wfile.write(f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode())
        self.wfile.flush()


def start(port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.seen, server.results, server.reply, server.after = [], [], "Hello from the test model.", ""
    server.models = [{"name": "qwen4:35b-a3b"}]
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    import time
    running = start(11434)
    print(running.server_port, flush=True)
    while True:
        time.sleep(60)
