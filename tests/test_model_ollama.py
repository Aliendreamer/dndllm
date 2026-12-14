"""The Ollama check (spec: Ollama check), against a fake Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import torch

from dndllm.cli import main
from dndllm.model import ollama_check
from dndllm.model.ollama_check import TEST_MODEL, Case, OllamaError, OllamaServer, run_check
from dndllm.model.qwen3 import Qwen3
from tests.cli_helpers import assert_clean_fail
from tests.model_fixtures import tiny_config, tiny_tokenizer

CASES = [Case("the goblin", " runs", [5, 6, 7]), Case("DC 15", " fire", [9, 10])]


class FakeOllama(BaseHTTPRequestHandler):
    models: list[str] = []
    replies: dict[str, dict] = {}
    calls: list[tuple[str, str]] = []
    created: list[dict] = []
    blob = b""

    def _handle(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        FakeOllama.calls.append((self.command, self.path))
        answer: dict = {}
        if self.path == "/api/tags":
            answer = {"models": [{"name": m} for m in FakeOllama.models]}
        elif self.path.startswith("/api/blobs/"):
            FakeOllama.blob = body
        elif self.path == "/api/create":
            FakeOllama.created.append(json.loads(body))
            FakeOllama.models.append(json.loads(body)["model"] + ":latest")
        elif self.path == "/api/generate":
            request = json.loads(body)
            if request["prompt"] not in FakeOllama.replies:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b'{"error": "model crashed"}')
                return
            answer = FakeOllama.replies[request["prompt"]]
        elif self.path == "/api/delete":
            FakeOllama.models.remove(json.loads(body)["model"] + ":latest")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    do_GET = do_POST = do_DELETE = _handle

    def log_message(self, *args):
        pass


def _replies(cases: list[Case]) -> dict[str, dict]:
    """What an Ollama that runs the model correctly answers."""
    return {c.prompt: {"response": c.reply, "context": c.ids} for c in cases}


@pytest.fixture
def url():
    FakeOllama.models, FakeOllama.calls, FakeOllama.created = ["other:latest"], [], []
    FakeOllama.replies = _replies(CASES)
    server = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def gguf(tmp_path):
    path = tmp_path / "m.gguf"
    path.write_bytes(b"model file")
    return path


def test_same_ids_pass_and_the_test_model_is_deleted(url, gguf):
    assert run_check(OllamaServer(url), gguf, CASES) == []
    assert FakeOllama.blob == b"model file"
    assert FakeOllama.models == ["other:latest"]


def test_a_differing_reply_is_reported(url, gguf):
    FakeOllama.replies["DC 15"]["response"] = " ice"
    (problem,) = run_check(OllamaServer(url), gguf, CASES)
    assert "DC 15" in problem and "' fire'" in problem and "' ice'" in problem


def test_differing_ids_are_reported(url, gguf):
    FakeOllama.replies["DC 15"]["context"] = [9, 11]
    (problem,) = run_check(OllamaServer(url), gguf, CASES)
    assert "DC 15" in problem and "[9, 10]" in problem and "[9, 11]" in problem
    assert FakeOllama.models == ["other:latest"]


def test_the_test_model_is_deleted_after_a_failure(url, gguf):
    del FakeOllama.replies["DC 15"]
    with pytest.raises(OllamaError, match="model crashed"):
        run_check(OllamaServer(url), gguf, CASES)
    assert FakeOllama.models == ["other:latest"]


def test_a_taken_name_is_never_touched(url, gguf):
    FakeOllama.models.append(f"{TEST_MODEL}:latest")
    with pytest.raises(OllamaError, match=TEST_MODEL):
        run_check(OllamaServer(url), gguf, CASES)
    assert FakeOllama.calls == [("GET", "/api/tags")]


@pytest.fixture
def quick(monkeypatch, tmp_path):
    """The CLI's check with a tiny untrained model and a tiny tokenizer."""
    tiny_tokenizer(tmp_path)
    monkeypatch.setattr(ollama_check, "CHECK_MODEL", tiny_config(context=64))
    monkeypatch.setattr(ollama_check, "TRAIN_STEPS", 1)
    return str(tmp_path)


def _expected(tokenizer_dir) -> list[Case]:
    from pathlib import Path

    return ollama_check.prepare(Path(tokenizer_dir), Path(tokenizer_dir) / "x.gguf")


def test_cli_pass_and_fail(url, quick, capsys):
    FakeOllama.replies = _replies(_expected(quick))
    argv = ["model", "ollama-check", "--url", url, "--tokenizer", quick]
    assert main(argv) == 0
    assert "PASS" in capsys.readouterr().out
    FakeOllama.replies = dict.fromkeys(FakeOllama.replies, {"response": "?", "context": [1]})
    assert main(argv) == 1
    assert_clean_fail(capsys, "differ")


def test_cli_unreachable_fails_cleanly(quick, capsys):
    argv = ["model", "ollama-check", "--url", "http://127.0.0.1:9", "--tokenizer", quick]
    assert main(argv) == 1
    assert_clean_fail(capsys, "127.0.0.1:9")


def test_cli_without_a_tokenizer_fails_cleanly(url, tmp_path, capsys):
    argv = ["model", "ollama-check", "--url", url, "--tokenizer", str(tmp_path / "nope")]
    assert main(argv) == 1
    assert_clean_fail(capsys, "nope")


def test_cli_with_an_unreadable_tokenizer_fails_cleanly(url, tmp_path, capsys):
    (tmp_path / "tokenizer.json").write_bytes(b"\x00LOCKED\x00 locked")
    argv = ["model", "ollama-check", "--url", url, "--tokenizer", str(tmp_path)]
    assert main(argv) == 1
    assert_clean_fail(capsys, "tokenizer.json", "git-crypt")


def test_the_check_model_takes_the_tokenizers_vocabulary(quick, monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_check, "CHECK_MODEL", tiny_config(context=64, vocab_size=999))
    assert len(_expected(quick)) == len(ollama_check.prompts())


def test_our_replies_come_from_the_rounded_weights_in_the_file():
    model = Qwen3(tiny_config())
    cos = model.model.cos.clone()
    ollama_check.round_like_the_file(model)
    for p in model.parameters():
        if p.dim() == 2:
            assert torch.equal(p, p.half().float())
    assert torch.equal(model.model.cos, cos)  # computed, not stored: stays exact
