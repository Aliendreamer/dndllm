"""Loading a checkpoint into Ollama for chat (spec language-model: Chat in Ollama)."""

import pytest

from dndllm.cli import main
from dndllm.model.chat import CHAT_TEMPLATE, STOP, load_into_ollama
from dndllm.model.ollama_check import OllamaError, OllamaServer
from dndllm.training.config import TrainingError
from dndllm.training.pairs import prompt_text
from tests.test_model_ollama import FakeOllama, url  # noqa: F401 - the fake server fixture
from tests.test_quiz_run import trained  # noqa: F401 - a tiny trained run


def _render(system: str, prompt: str) -> str:
    """What Ollama makes of the template for one question (Go template, the parts we use)."""
    head = f"<|im_start|>system\n{system}<|im_end|>\n" if system else ""
    return head + f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"


def test_the_template_is_the_trained_chat_format():
    assert "{{ .System }}" in CHAT_TEMPLATE and "{{ .Prompt }}" in CHAT_TEMPLATE
    filled = CHAT_TEMPLATE.replace("{{ if .System }}", "").replace("{{ end }}", "")
    filled = filled.replace("{{ .System }}", "D&D 5e 2024").replace("{{ .Prompt }}", "Q?")
    assert filled == prompt_text("D&D 5e", "2024", "Q?") == _render("D&D 5e 2024", "Q?")
    assert STOP == ["<|im_end|>", "<|endoftext|>"]


def test_load_exports_and_creates_the_chat_model(url, trained, tmp_path):  # noqa: F811
    path, checkpoints = trained
    gguf = load_into_ollama(OllamaServer(url), checkpoints[-1], path, "dndllm", "D&D 5e 2024")
    assert gguf.is_file() and gguf.parent.name == "export" and FakeOllama.blob == gguf.read_bytes()
    (body,) = FakeOllama.created
    assert body["model"] == "dndllm" and body["template"] == CHAT_TEMPLATE
    assert body["system"] == "D&D 5e 2024"
    assert body["parameters"]["stop"] == STOP and body["parameters"]["temperature"] == 0
    assert body["parameters"]["num_ctx"] == 64


def test_a_taken_name_is_refused_unless_replacing(url, trained):  # noqa: F811
    path, checkpoints = trained
    FakeOllama.models.append("dndllm:latest")
    with pytest.raises(OllamaError, match="--replace"):
        load_into_ollama(OllamaServer(url), checkpoints[-1], path, "dndllm", "x")
    assert not FakeOllama.created
    load_into_ollama(OllamaServer(url), checkpoints[-1], path, "dndllm", "x", replace=True)
    assert len(FakeOllama.created) == 1


def test_not_a_checkpoint_sends_nothing(url, trained, tmp_path):  # noqa: F811
    bad = tmp_path / "bad.pt"
    bad.write_bytes(b"x")
    with pytest.raises(TrainingError):
        load_into_ollama(OllamaServer(url), bad, trained[0], "dndllm", "x")
    assert not FakeOllama.created


def test_cli_load_and_unreachable_ollama(url, trained, capsys):  # noqa: F811
    path, checkpoints = trained
    args = ["model", "ollama-load", str(checkpoints[-1]), "--config", str(path)]
    assert main([*args, "--url", url]) == 0
    assert "ollama run dndllm" in capsys.readouterr().out
    assert main([*args, "--url", "http://127.0.0.1:9", "--replace"]) == 1
    assert "127.0.0.1:9" in capsys.readouterr().out


def test_a_taken_tagged_name_is_refused(url, trained):  # noqa: F811
    path, checkpoints = trained
    FakeOllama.models.append("dndllm:v2")
    with pytest.raises(OllamaError, match="--replace"):
        load_into_ollama(OllamaServer(url), checkpoints[-1], path, "dndllm:v2", "x")
