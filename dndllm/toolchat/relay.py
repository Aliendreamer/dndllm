"""A relay between the app and Ollama that records every chat call (design D1).

Requests and replies pass through unchanged, streamed ones piece by piece. A chat call that Ollama
answered becomes one line of `<folder>/<date>.jsonl`: the request as sent and the whole reply.
"""

from __future__ import annotations

import json
import sys
import threading
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPException, HTTPResponse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

CHAT = "/api/chat"
# All the app asks of Ollama. Any container of this machine can reach the relay, so nothing else
# passes: no pulling, creating or deleting of models.
ALLOWED = {("POST", CHAT), ("POST", "/api/embed"), ("GET", "/api/tags"), ("GET", "/api/version")}
WHERE = "/__relay"  # answered by the relay itself: the folder it records in
TIMEOUT = 900  # seconds without a byte from Ollama; loading a model and a long prompt take a while
PIECE = 1 << 16
# these describe one connection, not the message: each side of the relay sets its own
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "host"}
COUNTS = ("done_reason", "prompt_eval_count", "eval_count")


def assemble(data: bytes) -> dict | None:
    """The whole reply from Ollama's lines (one when not streamed); None when it did not finish."""
    content, calls, last = [], [], {}
    for line in data.splitlines():
        if not line.strip():
            continue
        try:
            last = json.loads(line)
        except json.JSONDecodeError:
            return None
        message = last.get("message") or {}
        content.append(message.get("content") or "")
        calls += message.get("tool_calls") or []
    if not last.get("done"):
        return None
    reply = {"content": "".join(content), "tool_calls": calls}
    return reply | {key: last[key] for key in COUNTS if key in last}


class Recorder:
    """Appends recorded calls to the day's file; calls may end at the same time."""

    def __init__(self, folder: Path) -> None:
        self.folder, self._lock = folder, threading.Lock()
        folder.mkdir(parents=True, exist_ok=True)

    def add(self, request: bytes, reply: bytes) -> None:
        whole = assemble(reply)
        if whole is None:
            return
        now = datetime.now(UTC)
        row = {"time": now.isoformat(), "request": json.loads(request), "reply": whole}
        line = json.dumps(row, ensure_ascii=False) + "\n"
        path = self.folder / f"{now:%Y-%m-%d}.jsonl"
        with self._lock, path.open("a", encoding="utf-8") as file:
            file.write(line)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    upstream: tuple[str, int]
    recorder: Recorder

    def log_message(self, *args: object) -> None:
        pass

    def _body(self) -> bytes:
        if "chunked" not in self.headers.get("Transfer-Encoding", "").lower():
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = b""
        while size := int(self.rfile.readline().split(b";")[0], 16):
            body += self.rfile.read(size)
            self.rfile.readline()
        while self.rfile.readline().strip():  # trailers
            pass
        return body

    def _pass(self) -> None:
        if self.path == WHERE:
            self._own(200, "text/plain", str(self.recorder.folder.resolve()))
            return
        if (self.command, self.path) not in ALLOWED:
            self.close_connection = True  # its body is not read
            self._own(403, "application/json", '{"error": "relay: not a call of the app"}')
            return
        body = self._body()
        conn = HTTPConnection(*self.upstream, timeout=TIMEOUT)
        try:
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            if body:
                headers["Content-Length"] = str(len(body))
            try:
                conn.request(self.command, self.path, body or None, headers)
                reply = conn.getresponse()
            except (OSError, HTTPException) as exc:
                self._unreachable(exc)
                return
            try:
                self._answer(body, reply)
            except (OSError, HTTPException):  # one side went away: the other must notice
                self.close_connection = True
        finally:
            conn.close()

    def _answer(self, body: bytes, reply: HTTPResponse) -> None:
        record = self.command == "POST" and self.path == CHAT and reply.status == 200
        empty = reply.status in (204, 304)
        sized = empty or reply.getheader("Content-Length") is not None
        self.send_response_only(reply.status, reply.reason)
        for name, value in reply.getheaders():
            if name.lower() not in HOP:
                self.send_header(name, value)
        if not sized:
            self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        seen = []
        while piece := reply.read1(PIECE):
            self.wfile.write(piece if sized else b"%x\r\n%b\r\n" % (len(piece), piece))
            self.wfile.flush()
            if record:
                seen.append(piece)
        if record:  # trouble here must not cost the app its answer
            try:
                self.recorder.add(body, b"".join(seen))
            except (OSError, ValueError) as exc:
                print(f"relay: a chat call was not recorded ({exc})", file=sys.stderr)
        if not sized:
            self.wfile.write(b"0\r\n\r\n")

    def _unreachable(self, exc: Exception) -> None:
        host, port = self.upstream
        body = json.dumps({"error": f"relay: Ollama at {host}:{port} did not answer ({exc})"})
        self._own(502, "application/json", body)

    def _own(self, status: int, kind: str, text: str) -> None:
        """A reply of the relay itself."""
        data = text.encode()
        self.send_response_only(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_DELETE = _pass


def make_relay(host: str, port: int, ollama: str, folder: Path) -> ThreadingHTTPServer:
    """A relay listening on host:port (port 0: any free one); `serve_forever` runs it."""
    to = urlsplit(ollama)
    if to.scheme != "http" or not to.hostname:
        raise ValueError(f"Ollama's address must look like http://host:11434, got {ollama!r}")
    handler = type(
        "Handler",
        (_Handler,),
        {"upstream": (to.hostname, to.port or 80), "recorder": Recorder(Path(folder))},
    )
    return ThreadingHTTPServer((host, port), handler)
