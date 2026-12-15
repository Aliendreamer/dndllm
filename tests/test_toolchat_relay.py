"""The recording relay (spec tool-chat: Recording relay), against a fake Ollama."""

import http.client
import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from dndllm.toolchat.relay import assemble, make_relay

LINES = [
    {"model": "m", "message": {"role": "assistant", "content": "Its AC "}, "done": False},
    {"model": "m", "message": {"role": "assistant", "content": "is 13."}, "done": False},
    {
        "model": "m",
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "f", "arguments": {"q": "é"}}}],
        },
        "done": False,
    },
    {
        "model": "m",
        "message": {"role": "assistant", "content": ""},
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 50,
        "eval_count": 5,
    },
]
STREAM = b"".join(json.dumps(line, ensure_ascii=False).encode() + b"\n" for line in LINES)


class FakeOllama(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    seen: list = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        self._reply(200, b'{"version":"1"}')

    def do_DELETE(self):
        self.seen.append((self.path, b""))
        self._reply(200, b"{}")

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.seen.append((self.path, body))
        if self.path == "/api/embed":
            return self._reply(200, b'{"embeddings":[[1]]}')
        if b"broken" in body:
            return self._reply(500, b'{"error":"tool not found"}')
        if b'"stream": false' in body:
            return self._reply(200, json.dumps(LINES[0] | {"done": True}).encode())
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for i in range(0, len(STREAM), 37):  # pieces that do not end at line ends
            piece = STREAM[i : i + 37]
            self.wfile.write(f"{len(piece):x}\r\n".encode() + piece + b"\r\n")
            self.wfile.flush()
        self.wfile.write(b"0\r\n\r\n")

    def _reply(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def serving(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def relay(tmp_path):
    FakeOllama.seen = []
    with serving(ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)) as upstream:
        server = make_relay("127.0.0.1", 0, f"http://127.0.0.1:{upstream}", tmp_path)
        with serving(server) as port:
            yield port


def send(port, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("POST" if body else "GET", path, body)
    reply = conn.getresponse()
    return reply.status, reply.read()


def recorded(folder, count=1):
    """The recorded calls; the relay writes them just after its reply, so wait a little."""
    until = time.monotonic() + 1
    while True:
        lines = [ln for f in sorted(folder.glob("*.jsonl")) for ln in f.read_text().splitlines()]
        if len(lines) >= count or time.monotonic() > until:
            return [json.loads(line) for line in lines]
        time.sleep(0.01)


def test_a_streamed_chat_call_passes_unchanged_and_is_recorded(relay, tmp_path):
    body = json.dumps({"model": "m", "messages": [{"role": "user", "content": "é?"}]}).encode()
    assert send(relay, "/api/chat", body) == (200, STREAM)
    assert FakeOllama.seen == [("/api/chat", body)]
    (row,) = recorded(tmp_path)
    assert row["request"] == json.loads(body) and row["time"]
    assert row["reply"] == {
        "content": "Its AC is 13.",
        "tool_calls": [{"function": {"name": "f", "arguments": {"q": "é"}}}],
        "done_reason": "stop",
        "prompt_eval_count": 50,
        "eval_count": 5,
    }


def test_a_whole_reply_is_recorded_too(relay, tmp_path):
    status, _ = send(relay, "/api/chat", b'{"stream": false}')
    assert status == 200 and recorded(tmp_path)[0]["reply"]["content"] == "Its AC "


def test_other_calls_pass_unrecorded(relay, tmp_path):
    assert send(relay, "/api/embed", b"{}") == (200, b'{"embeddings":[[1]]}')
    assert send(relay, "/api/version") == (200, b'{"version":"1"}')
    assert recorded(tmp_path) == []


def test_an_error_reply_passes_unrecorded(relay, tmp_path):
    assert send(relay, "/api/chat", b'{"broken": 1}') == (500, b'{"error":"tool not found"}')
    assert recorded(tmp_path) == []


def test_an_unreachable_ollama_gives_an_error_and_records_nothing(tmp_path):
    with serving(ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)) as gone:
        pass
    with serving(make_relay("127.0.0.1", 0, f"http://127.0.0.1:{gone}", tmp_path)) as port:
        status, body = send(port, "/api/chat", b"{}")
    assert status == 502 and b"Ollama" in body
    assert recorded(tmp_path) == []


def test_a_cut_off_stream_is_not_a_reply():
    assert assemble(STREAM[: len(STREAM) // 2]) is None


def test_a_request_sent_in_chunks_reaches_ollama_whole(relay, tmp_path):
    conn = http.client.HTTPConnection("127.0.0.1", relay, timeout=10)
    pieces = [b'{"messages": ', b"[]}"]
    conn.request("POST", "/api/chat", iter(pieces), encode_chunked=True,
                 headers={"Transfer-Encoding": "chunked"})
    assert conn.getresponse().read() == STREAM
    assert FakeOllama.seen == [("/api/chat", b"".join(pieces))]
    assert len(recorded(tmp_path)) == 1


def test_a_bad_ollama_address_is_refused(tmp_path):
    with pytest.raises(ValueError, match="http://host"):
        make_relay("127.0.0.1", 0, "ollama:11434", tmp_path)


def test_the_relay_says_where_it_records(relay, tmp_path):
    assert send(relay, "/__relay") == (200, str(tmp_path.resolve()).encode())
    assert FakeOllama.seen == []


def test_a_recording_that_fails_does_not_spoil_the_reply(relay, tmp_path, capsys):
    tmp_path.chmod(0o500)  # nothing can be written there
    try:
        assert send(relay, "/api/chat", b'{"messages": []}') == (200, STREAM)
    finally:
        tmp_path.chmod(0o700)
    assert send(relay, "/api/chat", b"not json") == (200, STREAM)
    assert "not recorded" in capsys.readouterr().err


@pytest.mark.parametrize(
    "method,path",
    [
        ("DELETE", "/api/delete"),
        ("POST", "/api/pull"),
        ("POST", "/api/create"),
        ("GET", "/api/chat"),
        ("POST", "/api/chat/../delete"),
        ("GET", "http://elsewhere/api/version"),
    ],
)
def test_only_the_calls_of_the_app_pass(relay, method, path):
    """Any container of this machine can reach the relay: it must not open all of Ollama."""
    conn = http.client.HTTPConnection("127.0.0.1", relay, timeout=10)
    conn.request(method, path, b"{}" if method != "GET" else None)
    assert conn.getresponse().status in (403, 501)
    assert FakeOllama.seen == []


def test_the_models_can_be_listed(relay):
    """The app's health check."""
    assert send(relay, "/api/tags")[0] == 200
