"""Does Ollama run our exported model the way our own code does? (design D4, D5)

A tiny model memorizes a little public-domain text, so each next token depends on everything
before it. Ollama imports it, and must write the same reply as we do to every prompt and split
the text into the same token ids.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

import torch
import torch.nn.functional as F
from tokenizers import Tokenizer

from dndllm.model.config import ModelConfig
from dndllm.model.export import read_tokenizer, write_gguf
from dndllm.model.qwen3 import Qwen3, greedy
from dndllm.tokenizer.config import SPECIAL_TOKENS
from dndllm.trial_run.text import load_text

TEST_MODEL = "dndllm-test"
# vocab_size is replaced with the tokenizer's
CHECK_MODEL = ModelConfig(vocab_size=1, context=256, layers=2, width=128, heads=2, ff_width=256)
TRAIN_STEPS = 120
TRAIN_LR = 3e-3
BATCH = 8
WINDOW = 48
EXCERPT = 3000  # characters of the bundled story to memorize
OUTPUT_TOKENS = 12
TIMEOUT = 120  # seconds; Ollama may have to load the model first

# Invented lines (no book text) with what tends to break tokenizers: dice notation, digits,
# accents, symbols, odd spacing.
LINES = (
    "The goblin deals 1d8+5 damage, or 2d6 + 3 on a hit (DC 15), from 60 ft. away.\n",
    "Café Ω: “naïve” heroes… roll 20! Twice — 🐉 wakes at midnight.\n",
    "don't  stop\n\n\tSHE'LL say: HELLO_world42; the old door opens slowly.\n",
)


class OllamaError(RuntimeError):
    """Ollama cannot be reached or refused a request; the message names the address."""


@dataclass(frozen=True)
class Case:
    """One prompt, our own code's reply, and our token ids for the two together."""

    prompt: str
    reply: str
    ids: list[int]


class OllamaServer:
    def __init__(self, url: str) -> None:
        self.url = url.rstrip("/")

    def _call(self, method: str, path: str, body: bytes | dict | None = None) -> dict:
        data = json.dumps(body).encode() if isinstance(body, dict) else body
        request = urllib.request.Request(f"{self.url}/api/{path}", data=data, method=method)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                answer = response.read()
            return json.loads(answer) if answer.strip() else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:200]
            raise OllamaError(f"{self.url}: {path} failed ({exc.code}: {detail})") from exc
        except OSError as exc:
            reason = getattr(exc, "reason", exc)
            raise OllamaError(f"cannot reach Ollama at {self.url} ({reason})") from exc
        except ValueError as exc:
            raise OllamaError(f"{self.url}: the answer to {path} is not JSON ({exc})") from exc

    def model_names(self) -> list[str]:
        return [m["name"] for m in self._call("GET", "tags").get("models") or []]

    def create(
        self,
        name: str,
        gguf_file: Path,
        template: str = "{{ .Prompt }}",  # passes the prompt through as it is
        system: str | None = None,
        parameters: dict | None = None,
    ) -> None:
        data = gguf_file.read_bytes()
        digest = f"sha256:{hashlib.sha256(data).hexdigest()}"
        self._call("POST", f"blobs/{digest}", data)
        files = {gguf_file.name: digest}
        body = {"model": name, "files": files, "template": template, "stream": False}
        if system:
            body["system"] = system
        if parameters:
            body["parameters"] = parameters
        self._call("POST", "create", body)

    def generate(self, name: str, prompt: str) -> tuple[str, list[int]]:
        """(the most likely reply, the token ids of prompt and reply together).

        Ollama makes the ids by tokenizing the text again, so they are not always the ids it
        generated: "." + newline may come back as one token.
        """
        options = {"temperature": 0, "num_predict": OUTPUT_TOKENS, "num_ctx": CHECK_MODEL.context}
        body = {"model": name, "prompt": prompt, "stream": False, "options": options}
        answer = self._call("POST", "generate", body)
        return answer.get("response") or "", answer.get("context") or []

    def delete(self, name: str) -> None:
        self._call("DELETE", "delete", {"model": name})


def _train(model: Qwen3, ids: list[int]) -> None:
    """Memorize `ids`."""
    data = torch.tensor(ids)
    window = min(WINDOW, len(ids) - 1)
    optimizer = torch.optim.AdamW(model.parameters(), lr=TRAIN_LR)
    for _ in range(TRAIN_STEPS):
        starts = torch.randint(0, len(data) - window, (BATCH,))
        idx = starts[:, None] + torch.arange(window)
        loss = F.cross_entropy(model(data[idx]).flatten(0, 1), data[idx + 1].flatten())
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()


@torch.no_grad()
def round_like_the_file(model: Qwen3) -> None:
    """Round the weights to 16 bits as the export does, so a near tie between two tokens goes
    the same way for us as for Ollama."""
    for p in model.parameters():
        if p.dim() == 2:
            p.copy_(p.half())


def prompts() -> list[str]:
    """The first half of each test line, and of a few lines of the story."""
    story = [line for line in load_text()[:EXCERPT].splitlines() if len(line) > 40][:3]
    return [line[: len(line) // 2].rstrip() for line in (*LINES, *story)]


def _case(model: Qwen3, tok: Tokenizer, prompt: str) -> Case:
    ids = tok.encode(prompt).ids
    stop = tok.token_to_id(SPECIAL_TOKENS[0])
    reply = tok.decode(greedy(model, ids, OUTPUT_TOKENS, stop=stop))
    return Case(prompt, reply, tok.encode(prompt + reply).ids)


def prepare(tokenizer_dir: Path, gguf_file: Path) -> list[Case]:
    """Train and export the tiny model; return what our own code does with each prompt."""
    tok = read_tokenizer(tokenizer_dir)
    torch.manual_seed(0)
    model = Qwen3(replace(CHECK_MODEL, vocab_size=tok.get_vocab_size()))
    _train(model, tok.encode(load_text()[:EXCERPT] + "".join(LINES) * 4).ids)
    write_gguf(model.eval(), tokenizer_dir, gguf_file)
    round_like_the_file(model)
    return [_case(model, tok, prompt) for prompt in prompts()]


def check_name_free(server: OllamaServer) -> None:
    if f"{TEST_MODEL}:latest" in server.model_names():
        raise OllamaError(f"{server.url} already has a model named {TEST_MODEL}; not touching it")


def run_check(server: OllamaServer, gguf_file: Path, cases: list[Case]) -> list[str]:
    """Import the file under a test name and compare; one message per prompt that differs."""
    check_name_free(server)
    problems = []
    try:
        server.create(TEST_MODEL, gguf_file)
        for case in cases:
            theirs = server.generate(TEST_MODEL, case.prompt)
            if theirs != (case.reply, case.ids):
                problems.append(
                    f"{case.prompt!r}\n    ours   {case.reply!r} {case.ids}"
                    f"\n    Ollama {theirs[0]!r} {theirs[1]}"
                )
    finally:
        if f"{TEST_MODEL}:latest" in server.model_names():
            server.delete(TEST_MODEL)
    return problems
