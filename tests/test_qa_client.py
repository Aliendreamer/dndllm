import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from dndllm.qa.client import ModelError, OllamaClient, Reply


class _Stub(BaseHTTPRequestHandler):
    received: list[dict] = []
    status = 200
    fail_first = 0  # answer this many requests with a server error first
    done_reason = "stop"

    def do_POST(self):  # noqa: N802 - the stdlib's name
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Stub.received.append({"path": self.path, "body": body})
        if _Stub.fail_first:
            _Stub.fail_first -= 1
            self.send_response(503)
            self.end_headers()
            return
        if _Stub.status != 200:
            self.send_response(_Stub.status)
            self.end_headers()
            self.wfile.write(b'{"error": "model \\"nope\\" not found"}')
            return
        reply = {
            "message": {"role": "assistant", "content": '{"pairs": []}'},
            "eval_count": 120,
            "eval_duration": 2_000_000_000,
            "prompt_eval_count": 300,
            "done_reason": _Stub.done_reason,
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def stub():
    _Stub.received, _Stub.status, _Stub.fail_first, _Stub.done_reason = [], 200, 0, "stop"
    server = HTTPServer(("127.0.0.1", 0), _Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_chat_request_and_reply(stub):
    client = OllamaClient(stub, "fake-model", keep_alive="1m", seed=7)
    reply = client.ask("system prompt", "document text")
    assert reply == Reply(
        text='{"pairs": []}',
        output_tokens=120,
        seconds=reply.seconds,
        gen_seconds=2.0,
        complete=True,
        input_tokens=300,
    )
    (request,) = _Stub.received
    assert request["path"] == "/api/chat"
    body = request["body"]
    assert body["model"] == "fake-model" and body["stream"] is False
    assert body["keep_alive"] == "1m"
    assert body["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "document text"},
    ]
    assert body["format"]["properties"]["pairs"]["items"]["required"] == [
        "question",
        "answer",
        "quote",
    ]
    assert body["options"]["seed"] == 7 and body["options"]["num_ctx"] == 8192


def test_tokens_per_second(stub):
    reply = OllamaClient(stub, "m", keep_alive="1m", seed=1).ask("s", "u")
    assert reply.tokens_per_second == 60.0


def test_model_error_names_the_model(stub):
    _Stub.status = 404
    with pytest.raises(ModelError, match="nope"):
        OllamaClient(stub, "nope", keep_alive="1m", seed=1).ask("s", "u")


def test_unreachable_address_is_named():
    with pytest.raises(ModelError, match="127.0.0.1:9"):
        OllamaClient(
            "http://127.0.0.1:9", "m", keep_alive="1m", seed=1, timeout=2, sleep=lambda s: None
        ).ask("s", "u")


def test_server_errors_are_retried_then_succeed(stub):
    _Stub.fail_first = 2
    waits: list = []
    client = OllamaClient(stub, "m", keep_alive="1m", seed=1, sleep=waits.append)
    assert client.ask("s", "u").text == '{"pairs": []}'
    assert len(_Stub.received) == 3 and waits == [5, 30]


def test_a_missing_model_is_not_retried(stub):
    _Stub.status = 404
    client = OllamaClient(stub, "nope", keep_alive="1m", seed=1, sleep=lambda s: None)
    with pytest.raises(ModelError):
        client.ask("s", "u")
    assert len(_Stub.received) == 1


def test_a_reply_cut_at_the_length_limit_is_marked_incomplete(stub):
    _Stub.done_reason = "length"
    assert not OllamaClient(stub, "m", keep_alive="1m", seed=1).ask("s", "u").complete


def test_a_chat_request_is_traced_with_its_tokens(stub, monkeypatch):
    from dndllm.qa import tracing
    from tests.test_qa_tracing import FakeMlflow

    mlflow = FakeMlflow()
    monkeypatch.setattr(tracing, "_mlflow", mlflow)
    OllamaClient(stub, "fake-model", keep_alive="1m", seed=7).ask("system prompt", "document text")
    (span,) = mlflow.spans
    assert span.name == "ollama_chat"
    assert [m["content"] for m in span.inputs["messages"]] == ["system prompt", "document text"]
    assert span.outputs["message"]["content"] == '{"pairs": []}'
    assert span.attributes["mlflow.chat.tokenUsage"] == {
        "input_tokens": 300,
        "output_tokens": 120,
        "total_tokens": 420,
    }
