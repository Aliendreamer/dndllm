"""The local model that writes pairs: Ollama's chat API over HTTP (design D4).

Requests use only the standard library. Document text goes to the configured address, which is
the local Ollama and never a cloud service (spec: Model-written pairs), and to the local MLflow
when tracing is on (tracing.py).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from dndllm.qa import tracing

NUM_CTX = 8192  # the longest document (~4.3k tokens) + the prompt + up to six pairs
TEMPERATURE = 0.2
PAIRS_SCHEMA = {
    "type": "object",
    "properties": {
        "pairs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "answer": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["question", "answer", "quote"],
            },
        }
    },
    "required": ["pairs"],
}


class ModelError(RuntimeError):
    """The model can't be reached or refused the request; the message names the address."""


@dataclass(frozen=True)
class Reply:
    text: str  # the model's raw reply: JSON text when it followed the schema
    output_tokens: int
    seconds: float  # wall time of the request
    gen_seconds: float  # the model's own generation time
    complete: bool = True  # False when the model stopped at the length limit
    input_tokens: int = 0  # as the model counts them; 0 when it doesn't say

    @property
    def tokens_per_second(self) -> float:
        return self.output_tokens / self.gen_seconds if self.gen_seconds else 0.0


class QAClient(Protocol):
    def ask(self, system: str, user: str) -> Reply: ...


RETRY_WAITS = (5, 30)  # seconds before each retry of a server error or timeout


def request_options(seed: int) -> dict:
    """Everything besides the prompt that shapes a reply; part of the reply cache key."""
    return {"temperature": TEMPERATURE, "num_ctx": NUM_CTX, "seed": seed, "format": PAIRS_SCHEMA}


def _messages(system: str, user: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class _Retryable(Exception):
    """A failure worth asking again: a server error or a timeout."""


class OllamaClient:
    def __init__(
        self,
        url: str,
        model: str,
        *,
        keep_alive: str,
        seed: int,
        timeout: float = 900,
        sleep: Callable[[float], object] = time.sleep,
    ):
        self.url, self.model = url.rstrip("/"), model
        self.keep_alive, self.seed, self.timeout, self.sleep = keep_alive, seed, timeout, sleep

    def ask(self, system: str, user: str) -> Reply:
        """One chat request, retried after a server error or timeout (a long run should not end
        on one bad request); a wrong model or bad request fails at once."""
        request = {
            "model": self.model,
            "messages": _messages(system, user),
            "options": request_options(self.seed),
        }
        model = {"mlflow.llm.model": self.model, "mlflow.llm.provider": "ollama"}
        with tracing.span("ollama_chat", "CHAT_MODEL", request, model) as span:
            reply = self._ask_with_retries(system, user)
            span.set_outputs({"message": {"role": "assistant", "content": reply.text}})
            tokens = {
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "total_tokens": reply.input_tokens + reply.output_tokens,
            }
            span.set_attributes({"mlflow.chat.tokenUsage": tokens, "complete": reply.complete})
        return reply

    def _ask_with_retries(self, system: str, user: str) -> Reply:
        for wait in RETRY_WAITS:
            try:
                return self._ask_once(system, user)
            except _Retryable:
                self.sleep(wait)
        try:
            return self._ask_once(system, user)
        except _Retryable as exc:
            raise exc.__cause__ from None  # type: ignore[misc]

    def _ask_once(self, system: str, user: str) -> Reply:
        body = {
            "model": self.model,
            "stream": False,
            "keep_alive": self.keep_alive,
            "format": PAIRS_SCHEMA,
            "options": {"temperature": TEMPERATURE, "num_ctx": NUM_CTX, "seed": self.seed},
            "messages": _messages(system, user),
        }
        request = urllib.request.Request(
            f"{self.url}/api/chat",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:200]
            error = ModelError(f"{self.url}: model {self.model} failed ({exc.code}: {detail})")
            if exc.code >= 500:
                raise _Retryable from error
            raise error from exc
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            error = ModelError(f"cannot reach the model at {self.url} ({reason})")
            raise _Retryable from error
        except ValueError as exc:
            raise ModelError(f"{self.url}: the answer is not JSON ({exc})") from exc
        return Reply(
            text=(data.get("message") or {}).get("content") or "",
            output_tokens=int(data.get("eval_count") or 0),
            seconds=time.monotonic() - start,
            gen_seconds=(data.get("eval_duration") or 0) / 1e9,
            complete=data.get("done_reason") != "length",
            input_tokens=int(data.get("prompt_eval_count") or 0),
        )
